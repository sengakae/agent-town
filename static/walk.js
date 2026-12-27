"use strict";

// Idle villagers walk around in their own space and only leave it to visit someone: see visits.js. With work to do or
// something to ask, they hurry back to their post. A space is an oval on their paved clearing: its middle and how far it reaches across and down, in
// percentages of map.png like PLACES. Their names cannot cover each other on a map at least 650 px wide.
const SPACES = {
  orchestrator: { middle: [50, 36.8], reach: [5.1, 2.8] },
  researcher: { middle: [28.1, 19.8], reach: [5.7, 3.1] },
  builder: { middle: [72.2, 48.7], reach: [5.4, 3.1] },
};
const STROLL_SPEED = 5, HURRY_SPEED = 14; // percent of the map's width a second
const MAP_HEIGHT = 1.2; // times its width
const REST_MS = [1500, 6000];
const STEP_MS = 170, WORK_STEP_MS = 300; // on the way somewhere, and in place while working
const POSES = [0, 1, 2, 1]; // columns of the sheet: one foot, standing, the other foot, standing
const FRONT = 0, LEFT = 1, RIGHT = 2, BACK = 3; // its rows
const LONGEST_FRAME_S = 0.1; // after a pause, such as a hidden window, go on from the same place

const stillness = matchMedia("(prefers-reduced-motion: reduce)");
const walkers = Object.fromEntries(Object.keys(SPACES).map((name) => {
  return [name, { at: PLACES[name], goal: PLACES[name], restUntil: performance.now() + rest() }];
}));

const errands = {}; // by villager: where a visit needs them, and which way they face there

function rest() {
  return REST_MS[0] + Math.random() * (REST_MS[1] - REST_MS[0]);
}

function somewhereIn({ middle, reach }) {
  const angle = Math.random() * 2 * Math.PI, far = Math.sqrt(Math.random()); // spread evenly over the oval
  return [middle[0] + Math.cos(angle) * far * reach[0], middle[1] + Math.sin(angle) * far * reach[1]];
}

function away(name) {
  const { middle, reach } = SPACES[name];
  return Math.hypot(...walkers[name].at.map((place, axis) => (place - middle[axis]) / reach[axis])) > 1.01; // rounding
}

/** Chooses where to go: on an errand first, then the post when needed, otherwise a new spot after each rest. */
function plan(name, needed, now) {
  const walker = walkers[name];
  if (errands[name]) return { ...walker, goal: errands[name].goal, restUntil: now + rest() };
  if (needed) return { ...walker, goal: PLACES[name], restUntil: now + rest() };
  if (walker.at !== walker.goal) return { ...walker, restUntil: now + rest() }; // rests once there
  return now < walker.restUntil ? walker : { ...walker, goal: somewhereIn(SPACES[name]) };
}

function move(walker, distance) {
  const { goal } = walker;
  const across = goal[0] - walker.at[0], down = (goal[1] - walker.at[1]) * MAP_HEIGHT;
  const left = Math.hypot(across, down);
  if (!left) return walker;
  const view = Math.abs(across) > Math.abs(down) ? (across < 0 ? LEFT : RIGHT) : (down < 0 ? BACK : FRONT);
  const part = distance / left;
  const at = part >= 1 ? goal : walker.at.map((from, axis) => from + (goal[axis] - from) * part);
  return { ...walker, at, view };
}

function show(item, { at }, view, pose) {
  item.style.left = `${at[0]}%`;
  item.style.top = `${at[1]}%`;
  item.style.setProperty("--view", view);
  item.style.setProperty("--pose", pose);
}

let lastFrame = performance.now();
function walk(now) {
  const seconds = Math.min((now - lastFrame) / 1000, LONGEST_FRAME_S);
  lastFrame = now;
  for (const name of Object.keys(walkers)) {
    const item = $(`map-${name}`)?.parentElement;
    if (!item) continue;
    if (stillness.matches) {
      walkers[name] = { ...walkers[name], at: PLACES[name], goal: PLACES[name] };
    }
    const needed = !item.classList.contains("idle");
    const busy = needed || errands[name] || away(name);
    const held = !busy && (speeches[name] || item.matches(":hover, :has(:focus-visible)")); // easy to read and click
    const before = walkers[name].at;
    if (!held && !stillness.matches) {
      walkers[name] = move(plan(name, needed, now), seconds * (busy ? HURRY_SPEED : STROLL_SPEED));
    }
    const walking = walkers[name].at !== before;
    const standing = errands[name]?.view ?? FRONT;
    const working = item.classList.contains("working") && !errands[name] && !stillness.matches; // not while talking
    const pose = walking || working ? POSES[Math.floor(now / (walking ? STEP_MS : WORK_STEP_MS)) % POSES.length] : 1;
    item.classList.toggle("away", away(name));
    show(item, walkers[name], walking ? walkers[name].view : standing, pose);
    placeBubble(name);
  }
  requestAnimationFrame(walk);
}
requestAnimationFrame(walk);
