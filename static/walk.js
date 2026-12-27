"use strict";

// Idle villagers stroll along their own bit of path. With work to do or something to ask, they hurry back to their post.
// Points are percentages of map.png, like PLACES. Routes stay apart, so names never cover each other on a map at least 576 px wide.
const STROLLS = {
  orchestrator: { aside: [48.5, 38], path: [[47.5, 44], [45, 52], [43.5, 59]] },
  researcher: { aside: [23, 19.5], path: [[33, 21.5], [35.5, 24]] },
  builder: { aside: [77, 48.5], path: [[66, 46.5], [63, 45.5]] },
};
const POST = 1; // where a villager's post comes in their route: after the point aside, before the path
const STROLL_SPEED = 5, HURRY_SPEED = 14; // percent of the map's width a second
const MAP_HEIGHT = 1.2; // times its width
const REST_MS = [3000, 11000];
const STEP_MS = 170;
const POSES = [0, 1, 2, 1]; // columns of the sheet: one foot, standing, the other foot, standing
const FRONT = 0, LEFT = 1, RIGHT = 2, BACK = 3; // its rows
const LONGEST_FRAME_S = 0.1; // after a pause, such as a hidden window, go on from the same place

const stillness = matchMedia("(prefers-reduced-motion: reduce)");
const walkers = Object.fromEntries(Object.entries(STROLLS).map(([name, { aside, path }]) => {
  const route = [aside, PLACES[name], ...path];
  return [name, { route, at: route[POST], from: POST, to: POST, restUntil: performance.now() + rest() }];
}));

function rest() {
  return REST_MS[0] + Math.random() * (REST_MS[1] - REST_MS[0]);
}

/** Chooses the next point once the villager has arrived, or turns them round when they are needed. */
function plan(walker, needed, now) {
  const { route, from, to } = walker;
  const fromPost = (point) => Math.abs(point - POST);
  if (walker.at !== route[to]) {
    return needed && fromPost(to) > fromPost(from) ? { ...walker, from: to, to: from } : walker;
  }
  if (needed) return { ...walker, from: to, to: to + Math.sign(POST - to) };
  if (from !== to) return { ...walker, from: to, restUntil: now + rest() }; // just arrived
  if (now < walker.restUntil) return walker;
  const choices = [to - 1, to + 1].filter((point) => route[point]);
  return { ...walker, to: choices[Math.floor(Math.random() * choices.length)] };
}

function move(walker, distance) {
  const goal = walker.route[walker.to];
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
      walkers[name] = { ...walkers[name], at: PLACES[name], from: POST, to: POST };
    }
    const needed = !item.classList.contains("idle");
    const held = !needed && item.matches(":hover, :has(:focus-visible)"); // easy to click
    const before = walkers[name].at;
    if (!held && !stillness.matches) {
      walkers[name] = move(plan(walkers[name], needed, now), seconds * (needed ? HURRY_SPEED : STROLL_SPEED));
    }
    const walking = walkers[name].at !== before;
    item.classList.toggle("walking", walking);
    show(item, walkers[name], walking ? walkers[name].view : FRONT, walking ? POSES[Math.floor(now / STEP_MS) % POSES.length] : 1);
  }
  requestAnimationFrame(walk);
}
requestAnimationFrame(walk);
