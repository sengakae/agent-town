"use strict";

// Speech bubbles, for what villagers say to each other. A new bubble replaces the villager's last one.
const READ_MS = 1500, READ_MS_PER_LETTER = 50, LETTERS_SHOWN = 90; // about three lines
const EDGE_PX = 6; // kept free between a bubble and the edge of the map
const TIPS = ["bottom left", "bottom right", "top left", "top right"]; // where the tip can sit; earlier ones win a tie
const OUTSIDE_COST = 1000; // a pixel off the map is worse than any pixel over another villager

const speeches = {}; // by villager: the bubble and its text

/** Returns how long the bubble stays, in milliseconds. */
function say(name, message) {
  const text = message.length > LETTERS_SHOWN ? `${message.slice(0, LETTERS_SHOWN).trimEnd()}…` : message;
  hush(name);
  const node = el("span", { className: "bubble" }, el("span", {}, text));
  const stays = READ_MS + text.length * READ_MS_PER_LETTER;
  const timer = setTimeout(hush, stays, name);
  speeches[name] = { node, timer };
  $(`map-${name}`)?.prepend(node);
  return stays;
}

function hush(name) {
  clearTimeout(speeches[name]?.timer);
  speeches[name]?.node.remove();
  delete speeches[name];
}

/** Gives a bubble the tip that fits best. It keeps it until the bubble would leave the map. */
function placeBubble(name) {
  const node = speeches[name]?.node;
  if (!node?.isConnected) return;
  const map = $("map").parentElement.getBoundingClientRect();
  if (node.dataset.tip && !outside(node.getBoundingClientRect(), map)) return;
  const others = [...document.querySelectorAll(`#map a:not(#map-${name}) > :not(.bubble)`)].map((part) => part.getBoundingClientRect());
  const cost = (tip) => {
    node.dataset.tip = tip;
    const box = node.getBoundingClientRect();
    return outside(box, map) * OUTSIDE_COST + others.reduce((sum, other) => sum + shared(box, other), 0);
  };
  const costs = TIPS.map(cost);
  node.dataset.tip = TIPS[costs.indexOf(Math.min(...costs))];
}

/** How many pixels a box sticks out of the map, over all sides. */
function outside(box, map) {
  const over = [map.left - box.left, box.right - map.right, map.top - box.top, box.bottom - map.bottom];
  return over.reduce((sum, side) => sum + Math.max(side + EDGE_PX, 0), 0);
}

/** The area two boxes share. */
function shared(a, b) {
  const across = Math.min(a.right, b.right) - Math.max(a.left, b.left), down = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return Math.max(across, 0) * Math.max(down, 0);
}
