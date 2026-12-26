# Final art plan

Done: the map (`art/village.py`) and the orchestrator's idle pose (`art/orchestrator-idle.txt`).

A pixel-art town at dusk. **Nobody's lantern is lit until they need you.** Lantern yellow already means "needs you" on the page, so the art saves it for that one moment.

## What to make

13 images, which become 7 files.

| File in `static/` | What | Pixel grid | Saved size |
|---|---|---|---|
| `map.png` | Town, no people | 480 x 576 | 1440 x 1728 (x3) |
| `orchestrator.png`, `researcher.png`, `builder.png` | 3 poses side by side: idle, working, waiting | 96 x 40 (each pose 32 x 40) | 384 x 160 (x4) |
| `orchestrator-face.png`, `researcher-face.png`, `builder-face.png` | Portrait | 64 x 64 | 256 x 256 (x4) |

- PNG. Characters need a transparent background; the map and portraits do not.
- Enlarge with nearest-neighbour, so pixels stay square.
- The map fills the whole right column, about 600 to 790 px wide on common screens.
- It is cropped to fit: up to 15% comes off each side on narrow windows. Keep anything important away from the edges.
- The approval box covers the bottom third when something is waiting. Keep that part quiet: gardens, paths, trees.
- No animation frames. The page already bobs whoever is working.

## Colours

| Use | Colours |
|---|---|
| Night and shadow | `#1a2539` `#22304a` `#2f4060` |
| Orchestrator's coat | `#46618c` |
| Water | `#2b4d70` |
| Grass and trees | `#1c3336` `#24403f` `#3a5f55` |
| Paths and stone | `#4c5a66` `#7a8794` |
| Moonlight | `#aebbd3` `#eef2fa` |
| Wood, brick, skin, cloth | `#4a3440` `#7a5145` `#b57b5c` `#e0ad8a` `#8a4a55` |
| **Lit lantern only** | `#ffc44d` |

Windows glow pale blue (`#aebbd3`), never yellow.

## Map layout

Positions are on the 480 x 576 grid, from the top left. They match where the page puts the agents today.

| Agent | Feet at | Keep plain for the name, below the feet | Building, behind them |
|---|---|---|---|
| Researcher | 134, 126 | x 84-184, y 126-161 | Small observatory, upper left |
| Orchestrator | 240, 224 | x 190-290, y 224-259 | Clock tower on the square, centre |
| Builder | 346, 293 | x 296-396, y 293-328 | Workshop, right, below the lake |

Paths join the three spots, and one leaves the square at the bottom edge near x 150, with a branch to the right edge. The lake fills the top right corner. Trees go on the left edge and along the bottom.

## Prompts

Add this to the end of every prompt:

> Style: 16-bit era pixel art, crisp square pixels, no anti-aliasing, no blur, no gradients, limited palette of deep navy, slate blue, dark teal green, grey stone, muted brown and pale moonlight blue. Quiet dusk mood, soft moonlight from the upper left. Original design. No text, no letters, no logo, no watermark.

### Map (5:6, taller than wide)

> Top-down three-quarter view of a tiny village at dusk, for a game map. Portrait format, taller than wide. A round stone square in the upper middle with a slim clock tower behind it. A stone path leads up and left to a round clearing with a small domed observatory behind it. Another path leads down and right to a round clearing with a timber workshop behind it. A third path winds down through quiet gardens and leaves through the bottom edge. A still lake fills the top right corner. Dark trees along the left edge and the bottom. The three clearings are flat, plain and empty. Windows glow faint pale blue. Unlit lamp posts. No people, no animals, no yellow light.

### Characters (one image per pose)

Make the idle pose first, then give that image to the tool as the reference for the other two.

Start each prompt with:

> Full-body game character sprite, one figure, facing the viewer in three-quarter view, large head and small body, readable at 40 pixels tall, centred, feet at the bottom, plain flat magenta background, no shadow on the ground.

Then the character:

| Agent | Description |
|---|---|
| Orchestrator | The town's lamplighter: long slate-blue coat, flat cap, a tall lamplighter's pole. |
| Researcher | The town's stargazer: dark teal hooded cloak, round glasses, a satchel of rolled charts. |
| Builder | The town's carpenter: rolled sleeves, muted red apron, tool belt, a pencil behind one ear. |

Then the pose:

| Pose | Orchestrator | Researcher | Builder |
|---|---|---|---|
| Idle | Leaning on the pole, small unlit lantern at the belt | Hands in sleeves, small unlit lantern at the belt | Arms folded, small unlit lantern at the belt |
| Working | Pointing the way with the pole, lantern unlit | Reading an open chart, lantern unlit | Swinging a hammer, lantern unlit |
| Waiting | One arm high, holding up a brightly lit yellow lantern, looking at the viewer | Same | Same |

### Portraits (square)

> Head-and-shoulders portrait of [description from the table above], calm friendly expression, facing slightly right, filling the frame, plain dark navy background.

Use the finished idle pose as the reference.

## Order of work

1. **Orchestrator idle.** It sets the style. Do not go on until you like it at real size, about 48 x 60 px on screen.
2. **Map.** Check the three clearings against the layout table.
3. **Other idle poses,** then working and waiting.
4. **Portraits.** Optional: the page has nowhere to show them yet.

Image tools rarely follow an exact pixel grid. Expect to shrink each result to its grid, snap it to the palette, cut out the background and fix a few pixels by hand.

## Check before accepting

- [ ] Each pose is recognisable at 48 x 60 px, without colour.
- [ ] Yellow appears only in the three waiting poses.
- [ ] Names stay readable below each agent.
- [ ] Feet sit on the same line in all three poses, so nobody jumps when the status changes.
- [ ] You have the right to use every image, including anything from an asset pack.

## Page changes once the art exists

- `style.css`: use `map.png`, and show the right pose in place of each circle.
- `app.js`: draw the character instead of the initial. Keep the name and status text, so status never depends on the picture alone.
- `app.js` and `style.css`: 64 px portraits in the chat and on task pages, if you make them.
- A new specialist without art keeps its circle.
