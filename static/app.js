"use strict";

const POLL_MS = 1000;
const MISCLICK_GUARD_MS = 700;
const NEARLY_FULL_PERCENT = 90;
const EVENT_LABELS = {
  delegated: "Handed over",
  tool: "Used a tool",
  tool_error: "Tool refused or failed",
  asked: "Asked you",
  approved: "You approved",
  denied: "You declined",
  expired: "Stopped waiting",
  done: "Finished",
  failed: "Failed",
};
// Where each agent stands on the map (drawn by art/village.py), as percentages from its left and top edges.
const PLACES = { orchestrator: [50, 36], researcher: [28, 19], carpenter: [72, 48], librarian: [26, 48.8] };
const MINUTE_HAND = 7, HOUR_HAND = 4; // in pixels of the map's art
const DRAWN = ["orchestrator", "researcher", "carpenter", "librarian"]; // agents with a sheet in static/characters/, such as "carpenter"; the rest get a circle
const STATUS_LABELS = {
  working: "Working", waiting: "Waiting", asking: "Needs you", idle: "Idle", done: "Done", failed: "Failed",
};

const $ = (id) => document.getElementById(id);
const drawn = {}; // what each pane last showed, so an unchanged pane is left alone
const chosen = new Set(); // tasks ticked for deleting together
const attached = []; // files picked for the next message
const PICTURE = /\.(png|jpe?g|gif|webp)$/i; // the kinds the server shows in the chat
let queueChangedAt = 0;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children); // strings become text, never HTML
  return node;
}

function draw(id, data, build) {
  const key = JSON.stringify(data);
  if (drawn[id] === key) return false;
  drawn[id] = key;
  const pane = $(id);
  const focusedId = pane.contains(document.activeElement) ? document.activeElement.id : "";
  pane.replaceChildren(...build());
  if (focusedId) $(focusedId)?.focus();
  return true;
}

function time(utc) {
  const date = new Date(utc.replace(" ", "T") + "Z");
  return el("time", { dateTime: date.toISOString(), title: date.toLocaleString() },
    date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
}

function status(name) {
  return el("span", { className: `status ${name}` }, STATUS_LABELS[name]);
}

function capitalize(name) {
  return name[0].toUpperCase() + name.slice(1);
}

async function call(path, body) {
  const options = body instanceof Blob ? { method: "POST", body } : body && {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Can't reach the town. Start it with server.py and this page will reconnect.");
  }
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.error), { status: response.status });
  return data;
}

function selectedTask() {
  return Number(/^#task-(\d+)$/.exec(location.hash)?.[1]) || null;
}

function agentsIn(state) {
  const asking = new Set(state.approvals.map((a) => a.task_id));
  const handedOut = state.tasks.some((t) => t.status === "working"); // the orchestrator waits for the result
  return [
    {
      name: "orchestrator", description: "The one you talk to.",
      status: !state.busy ? "idle" : handedOut ? "waiting" : "working",
    },
    ...state.specialists.map((specialist) => {
      const active = state.tasks.filter((t) => t.specialist === specialist.name && t.status === "working");
      const task = active.find((t) => asking.has(t.id)) ?? active[0]; // the one that needs the user comes first
      return { ...specialist, task, status: !task ? "idle" : asking.has(task.id) ? "asking" : "working" };
    }),
  ];
}

function resetTime(at) {
  const date = new Date(at);
  const soon = date - Date.now() < 24 * 60 * 60 * 1000;
  return date.toLocaleString([], soon ? { hour: "numeric", minute: "2-digit" }
    : { weekday: "short", hour: "numeric", minute: "2-digit" });
}

function drawUsage({ limits, problem }) {
  draw("usage", [limits, problem], () => {
    if (!limits) return [el("p", { className: "empty" }, problem ?? "Checking Claude usage.")];
    if (!limits.length) return [el("p", { className: "empty" }, "This Claude login has no plan limits to show.")];
    return limits.map((limit) => el("label", { className: limit.percent >= NEARLY_FULL_PERCENT ? "nearly-full" : "" },
      el("strong", {}, limit.name),
      el("progress", { max: 100, value: Math.min(limit.percent, 100) }),
      el("span", {}, `${Math.round(limit.percent)}% used${limit.resets_at ? `, resets ${resetTime(limit.resets_at)}` : ""}`)));
  });
}

function figure(agent) {
  if (!DRAWN.includes(agent.name)) {
    return el("span", { className: "circle" }, agent.status === "asking" ? "!" : agent.name[0].toUpperCase());
  }
  const sprite = el("span", { className: "sprite" });
  sprite.style.backgroundImage = `url("characters/${agent.name}.png")`;
  return sprite;
}

/** The village's light at an hour of this computer's clock. */
function lightAt(hour) {
  if (hour < 5 || hour >= 20) return "night";
  if (hour < 8) return "sunrise";
  return hour < 17 ? "day" : "sunset";
}

/** The hands on the clock tower, one square for each pixel of the map's art. */
function drawClock(hour, minute, label) {
  const canvas = el("canvas", { width: 2 * MINUTE_HAND + 1, height: 2 * MINUTE_HAND + 1 });
  const pen = canvas.getContext("2d");
  pen.fillStyle = "#1a2539";
  for (const [length, turn] of [[MINUTE_HAND, minute / 60], [HOUR_HAND, (hour + minute / 60) / 12]]) {
    const angle = turn * 2 * Math.PI;
    for (let far = 0; far <= length; far++) {
      pen.fillRect(MINUTE_HAND + Math.round(Math.sin(angle) * far), MINUTE_HAND - Math.round(Math.cos(angle) * far), 1, 1);
    }
  }
  const clock = el("li", { className: "clock", title: label }, canvas);
  clock.setAttribute("aria-hidden", "true");
  return clock;
}

function drawMap(agents) {
  const now = new Date(), hour = now.getHours(), minute = now.getMinutes();
  const label = now.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  $("map").dataset.light = lightAt(hour);
  draw("map", [agents, label], () => [drawClock(hour, minute, label), ...agents.map((agent, index) => {
    const spot = el("a", {
      id: `map-${agent.name}`, href: agent.task ? `#task-${agent.task.id}` : "#chat", title: agent.description,
    },
      speeches[agent.name]?.node ?? "", // keeps talking when the map is redrawn
      figure(agent),
      el("strong", {}, capitalize(agent.name)),
      el("span", {}, STATUS_LABELS[agent.status]));
    const item = el("li", { className: agent.status }, spot);
    const [left, top] = PLACES[agent.name] ?? [20 + index * 10, 70]; // newcomers line up below the others
    item.style.left = `${left}%`;
    item.style.top = `${top}%`;
    return item;
  })]);
}

function drawAgents(agents) {
  draw("agents", [agents, selectedTask()], () => agents.map((agent, index) => {
    const name = index ? el("span", {}, capitalize(agent.name))
      : el("a", { href: "#chat", id: "chat-link" }, capitalize(agent.name));
    if (!index && !selectedTask()) name.setAttribute("aria-current", "page");
    return el("li", { title: agent.description }, name, status(agent.status));
  }));
}

function drawTasks(state) {
  const asking = new Set(state.approvals.map((a) => a.task_id));
  const finished = new Set(state.tasks.filter((t) => t.status !== "working").map((t) => t.id));
  [...chosen].filter((id) => !finished.has(id)).forEach((id) => chosen.delete(id)); // gone, or not deletable
  $("delete-chosen").hidden = !chosen.size;
  $("delete-chosen").textContent = `Delete ${chosen.size} selected`;
  draw("tasks", [state.tasks, [...asking], selectedTask(), [...chosen]], () => {
    if (!state.tasks.length) return [el("li", { className: "empty" }, "Work you hand out shows up here.")];
    const projects = new Map(); // newest project first, like the tasks; not Map.groupBy, which older Mac WebViews lack
    for (const task of state.tasks) {
      if (!projects.has(task.project)) projects.set(task.project, []);
      projects.get(task.project).push(task);
    }
    return [...projects].map(([project, tasks]) => el("li", { className: "project" },
      el("h3", {}, project),
      el("ul", {}, ...tasks.map((task) => taskItem(task, asking)))));
  });
}

function taskItem(task, asking) {
  const link = el("a", { href: `#task-${task.id}`, id: `task-link-${task.id}` }, task.title);
  if (task.id === selectedTask()) link.setAttribute("aria-current", "page");
  const tick = el("input", {
    type: "checkbox", id: `choose-${task.id}`, checked: chosen.has(task.id), disabled: task.status === "working",
    title: task.status === "working" ? "Still being worked on" : "Select to delete",
  });
  tick.setAttribute("aria-label", `Select ${task.title}`);
  tick.addEventListener("change", () => {
    if (tick.checked) chosen.add(task.id);
    else chosen.delete(task.id);
    act(refresh);
  });
  return el("li", {}, tick, link, status(asking.has(task.id) ? "asking" : task.status));
}

function drawApprovals(state) {
  const count = state.approvals.length;
  const title = count ? `${count} ${count === 1 ? "thing needs" : "things need"} you` : "Nothing needs you";
  if ($("needs-title").textContent !== title) $("needs-title").textContent = title;
  document.title = count ? `(${count}) MomenTown` : "MomenTown";
  document.body.classList.toggle("needs-you", count > 0);
  const changed = draw("approvals", state.approvals, () => {
    return state.approvals.map((approval) => el("article", {},
      el("h3", {}, approval.summary),
      el("p", {}, `${capitalize(approval.specialist)}, for `,
        el("a", { href: `#task-${approval.task_id}` }, approval.task_title)),
      diff(approval.preview),
      el("div", { className: "answers" },
        answerButton(approval, "approved", "Approve"),
        answerButton(approval, "approved_all", "Approve all for this task"),
        answerButton(approval, "denied", "Decline"))));
  });
  if (changed) queueChangedAt = Date.now();
}

function diff(preview) {
  const kinds = { "+": "added", "-": "removed", "@": "place" };
  return el("pre", { tabIndex: 0 }, ...preview.split("\n").map((line) =>
    el("span", { className: kinds[line[0]] ?? "" }, line + "\n")));
}

function answerButton(approval, decision, label) {
  const button = el("button", { type: "button", id: `${decision}-${approval.id}`, className: decision }, label);
  button.setAttribute("aria-label", `${label}: ${approval.summary}`);
  button.addEventListener("click", () => {
    // Cards move up when one is answered, so a double click must not answer the next one unseen.
    if (Date.now() - queueChangedAt < MISCLICK_GUARD_MS) return;
    act(() => call(`/api/approvals/${approval.id}`, { decision }));
  });
  return button;
}

function drawChat(state) {
  const waiting = state.approvals.length > 0;
  return drawView("Chat", [state.chat, state.busy, waiting], () => {
    const messages = state.chat.map((event) => el("article", { className: `${event.actor} ${event.kind}` },
      el("header", {}, el("strong", {}, event.actor === "user" ? "You" : "Orchestrator"), time(event.at)),
      event.kind === "failed" ? el("p", {}, `That didn't work: ${event.body}`)
        : el("div", { className: "markdown" }, ...markdown(event.body)))); // yours too, for what you attached
    if (state.busy) {
      messages.push(el("p", { className: "empty" }, waiting ? "Waiting for your answer." : "Working on it."));
    } else if (!messages.length) {
      messages.push(el("p", { className: "empty" }, "Ask for something to be looked up, written, or both."));
    }
    return messages;
  });
}

function drawTask({ task, events }) {
  return drawView(task.title, [task, events], () => [
    el("p", { className: "empty" }, `${capitalize(task.specialist)}. ${STATUS_LABELS[task.status]}.`),
    el("details", {}, el("summary", {}, "Brief"), el("p", {}, task.brief)),
    el("ol", {}, ...events.map((event) => el("li", { className: event.kind },
      time(event.at), el("strong", {}, EVENT_LABELS[event.kind] ?? event.kind), eventBody(event)))),
  ]);
}

function eventBody(event) {
  if (event.kind === "done") return el("div", { className: "markdown" }, ...markdown(event.body));
  if (event.kind !== "tool") return el("p", {}, event.body);
  const split = event.body.indexOf(" ");
  return el("details", {}, el("summary", {}, event.body.slice(0, split)), el("p", {}, event.body.slice(split + 1)));
}

function drawView(title, data, build) {
  const view = $("view");
  const switched = $("view").dataset.hash !== location.hash;
  const atEnd = view.scrollHeight - view.scrollTop - view.clientHeight < 60;
  $("view-title").textContent = title;
  const open = switched ? [] : [...view.querySelectorAll("details")].map((d) => d.open);
  if (draw("view", [location.hash, data], build)) {
    view.querySelectorAll("details").forEach((d, i) => { d.open = open[i] ?? false; });
    if (switched || atEnd) view.scrollTop = view.scrollHeight;
  }
  view.dataset.hash = location.hash;
}

async function refresh() {
  const taskId = selectedTask();
  const missing = (error) => {
    if (error.status !== 404) throw error;
    location.hash = "chat"; // an old link must not keep approvals from showing
  };
  const [state, detail] = await Promise.all([
    call("/api/state"), taskId && call(`/api/tasks/${taskId}`).catch(missing),
  ]);
  if (taskId !== selectedTask()) return; // the user moved on while this loaded
  const agents = agentsIn(state);
  drawUsage(state.usage);
  drawAgents(agents);
  drawMap(agents);
  relay(state);
  drawTasks(state);
  drawApprovals(state);
  if (detail) drawTask(detail);
  else drawChat(state);
  $("composer").hidden = $("new-chat").hidden = Boolean(detail);
  $("delete-task").hidden = !detail || detail.task.status === "working";
  $("send").disabled = state.full; // more can be asked while it works, up to a few at once
  $("new-chat").disabled = state.busy;
  $("stop").hidden = !state.busy;
}

let lastProblem = "";
function showProblem(text, fromPolling = false) {
  if (fromPolling && !text && !lastProblem) return; // keep an action's error until the next action
  lastProblem = fromPolling ? text : "";
  if ($("problem").textContent !== text) $("problem").textContent = text;
}

async function act(action) {
  try {
    await action();
    showProblem("");
    await refresh();
    return true;
  } catch (error) {
    showProblem(error.message);
    return false;
  }
}

async function poll() {
  try {
    await refresh();
    showProblem("", true);
  } catch (error) {
    showProblem(error.message, true);
  }
  setTimeout(poll, POLL_MS);
}

$("composer").addEventListener("submit", async (event) => {
  event.preventDefault();
  if ($("send").disabled) return;
  const text = $("message").value.trim(), files = [...attached];
  if (!text && !files.length) return;
  $("send").disabled = true;
  const sent = await act(async () => {
    const saved = await Promise.all(files.map((file) => call(`/api/uploads?name=${encodeURIComponent(file.name)}`, file)));
    const links = files.map((file, i) =>
      `${PICTURE.test(file.name) ? "!" : ""}[${file.name.replace(/[[\]]/g, "")}](${saved[i].path})`);
    await call("/api/messages", { text: [text, ...links].filter(Boolean).join("\n\n") });
  });
  if (!sent) { $("send").disabled = false; return; }
  $("message").value = "";
  attached.length = 0;
  drawAttachments();
});
function drawAttachments() {
  $("attachments").replaceChildren(...attached.map((file, i) => el("li", {}, file.name,
    el("button", { type: "button", title: `Remove ${file.name}`, ariaLabel: `Remove ${file.name}`,
      onclick: () => { attached.splice(i, 1); drawAttachments(); } }, "×"))));
}
$("attach").addEventListener("click", () => $("attach-input").click());
$("attach-input").addEventListener("change", () => {
  attached.push(...$("attach-input").files);
  $("attach-input").value = ""; // so picking the same file again still counts
  drawAttachments();
});
$("message").addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  $("composer").requestSubmit();
});
$("new-chat").addEventListener("click", () => act(() => call("/api/new-chat", {})));
$("stop").addEventListener("click", async () => {
  $("stop").disabled = true;
  await act(() => call("/api/stop", {}));
  $("stop").disabled = false;
});
/** Asks first, then deletes these tasks for good. */
function confirmDelete(ids) {
  const dialog = $("confirm-delete"), many = ids.length > 1;
  $("confirm-delete-title").textContent = many ? `Delete ${ids.length} tasks?` : "Delete this task?";
  $("confirm-delete-yes").textContent = many ? `Delete ${ids.length} tasks` : "Delete task";
  dialog.returnValue = ""; // Escape keeps whatever the last answer was
  dialog.onclose = () => dialog.returnValue === "delete" && act(async () => {
    await call("/api/tasks/delete", { ids });
    ids.forEach((id) => chosen.delete(id));
    if (ids.includes(selectedTask())) location.hash = "chat";
  });
  dialog.showModal();
}
$("delete-task").addEventListener("click", () => confirmDelete([selectedTask()]));
$("delete-chosen").addEventListener("click", () => confirmDelete([...chosen]));
window.addEventListener("hashchange", () => act(refresh));

poll();
