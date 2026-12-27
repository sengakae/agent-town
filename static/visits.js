"use strict";

// Villagers visit each other when work changes hands. Whoever hands it out walks over, and whoever finishes it walks to
// the town square to report. One visit at a time, as the same villager is often in the next one.
const BESIDE = 8; // percent of the map's width between two who talk
const CHECK_MS = 100;
const smallTalk = (title) => ({ // for tasks without lines of their own
  ask: `Hey, got a minute? It's about this: “${title}”.`,
  answer: "Sure, leave it with me!",
  done: `I'm back! “${title}” is all done.`,
  thanks: "Lovely, thank you!",
  sorry: `Sorry, “${title}” got the better of me.`,
  comfort: "No worries, thanks for trying.",
});

const visits = []; // waiting for their turn
let lastState = null, visiting = false;

const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Plans a visit for each task that started or ended since last time. */
function relay(state) {
  const before = new Map(lastState?.tasks.map((task) => [task.id, task.status]));
  const changed = lastState ? state.tasks.filter((task) => before.get(task.id) !== task.status) : []; // nothing is new at first
  lastState = state;
  if (state.chat.at(-1)?.kind === "stopped") return void visits.splice(0); // a task that failed on its own still gets its visit
  if (document.hidden) return; // nobody is watching, and they would have to catch up later
  // Passing a task on ends it and starts the next at once, so both show up together.
  const passedOn = new Set(changed.filter((task) => !before.has(task.id)).map((task) => task.asker));
  for (const task of changed.reverse().filter((task) => SPACES[task.specialist])) { // oldest first
    const lines = { ...smallTalk(task.title), ...JSON.parse(task.talk ?? "null") };
    if (!before.has(task.id)) visits.push([task.asker, task.specialist, lines.ask, lines.answer]);
    if (task.status === "done" && !passedOn.has(task.specialist)) visits.push([task.specialist, "orchestrator", lines.done, lines.thanks]);
    if (task.status === "failed") visits.push([task.specialist, "orchestrator", lines.sorry, lines.comfort]);
  }
  makeVisits();
}

async function makeVisits() {
  if (visiting) return;
  visiting = true;
  while (visits.length) await visit(...visits.shift());
  visiting = false;
}

async function visit(guest, host, line, answer) {
  const [x, y] = PLACES[host];
  const fromLeft = roadBetween(guest, host).at(-1)[0] < x; // the side they arrive on
  errands[host] = { goal: PLACES[host], view: fromLeft ? LEFT : RIGHT };
  errands[guest] = { goal: [x + (fromLeft ? -BESIDE : BESIDE), y], view: fromLeft ? RIGHT : LEFT };
  while (!stillness.matches && [guest, host].some((name) => walkers[name].at !== errands[name].goal)) await pause(CHECK_MS);
  await pause(say(guest, line));
  await pause(say(host, answer));
  for (const name of [guest, host]) {
    delete errands[name];
    walkers[name] = headFor(walkers[name], PLACES[name]); // straight home, before any stroll
  }
}
