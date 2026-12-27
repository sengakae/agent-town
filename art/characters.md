# Character prompts

Prompts for our own orchestrator, researcher, builder and librarian, in a tiny 16-bit RPG style.

Rules for every character: a JRPG sprite with a big rounded head and a slim body; teenager to young adult; human, with the face visible.

## How to use

1. Paste a character's prompt and pick the best standing figure. Do the orchestrator first.
2. For the others, attach the finished orchestrator and add: "Match the pixel size, proportions, outline and shading of the attached figure. Do not copy its face or clothes."
3. With a finished figure attached, paste the walking sheet prompt.
4. Clean up the result to fit the sheet below, and save it as `static/characters/<name>.png`. Then add the name to `DRAWN` in `static/app.js`; until then the agent is a circle.

## Orchestrator: the lamplighter

> Pixel art sprite of a single tiny game character: a young adult village lamplighter, about 20. Short, tousled bright blue hair with cyan highlights, cyan eyes, long dark slate-blue coat with cream trim, red scarf, dark boots. He holds a small unlit iron lantern with dark blue glass close against his body. Calm and kind.
>
> Pose: standing still, facing the viewer, arms close to the body, feet together.
>
> Style: 16-bit Japanese RPG sprite, big rounded head, slim body, about two heads tall. The figure is only 16 pixels wide and 22 pixels tall, enlarged so every pixel is a large, crisp square on one even grid. The head and hair take up the top 12 rows; the body is narrower than the head, with slim arms and small feet. Eyes are two pixels wide and three tall: a dark lash, then white beside a bright iris; no nose, almost no mouth. A one-pixel outline, black around the body and a dark shade of the hair's own colour around the hair. Flat colours, two or three shades per material, one small highlight on the hair, light from above. At most 20 colours. Strong contrast, readable at a glance.
>
> Plain flat magenta background (#ff00ff). No anti-aliasing, blur, gradients, dithering, ground shadow, scenery, text or watermark. No yellow and no glowing light. Original character design.

## Researcher: the stargazer

> Pixel art sprite of a single tiny game character: a village stargazer in her late teens. Long blue-white hair with a fringe, violet eyes, round glasses with cyan lenses pushed up on her hair, teal cloak over a dark navy tunic, brown satchel strap, one rolled cream star chart held against the chest. Curious and thoughtful.
>
> Pose: standing still, facing the viewer, arms close to the body, feet together.
>
> Style: 16-bit Japanese RPG sprite, big rounded head, slim body, about two heads tall. The figure is only 16 pixels wide and 22 pixels tall, enlarged so every pixel is a large, crisp square on one even grid. The head and hair take up the top 12 rows; the body is narrower than the head, with slim arms and small feet. Eyes are two pixels wide and three tall: a dark lash, then white beside a bright iris; no nose, almost no mouth. A one-pixel outline, black around the body and a dark shade of the hair's own colour around the hair. Flat colours, two or three shades per material, one small highlight on the hair, light from above. At most 20 colours. Strong contrast, readable at a glance.
>
> Plain flat magenta background (#ff00ff). No anti-aliasing, blur, gradients, dithering, ground shadow, scenery, text or watermark. No yellow and no glowing light. Original character design.

## Builder: the carpenter

> Pixel art sprite of a single tiny game character: a young adult village carpenter, about 20. Pink hair with one lock over her shoulder, brick-red headband, green eyes, a pencil behind one ear, cream shirt with rolled sleeves, muted brick-red apron, dark leather tool belt, brown boots, a small hammer with a grey head held close against the body. Confident and friendly.
>
> Pose: standing still, facing the viewer, arms close to the body, feet together.
>
> Style: 16-bit Japanese RPG sprite, big rounded head, slim body, about two heads tall. The figure is only 16 pixels wide and 22 pixels tall, enlarged so every pixel is a large, crisp square on one even grid. The head and hair take up the top 12 rows; the body is narrower than the head, with slim arms and small feet. Eyes are two pixels wide and three tall: a dark lash, then white beside a bright iris; no nose, almost no mouth. A one-pixel outline, black around the body and a dark shade of the hair's own colour around the hair. Flat colours, two or three shades per material, one small highlight on the hair, light from above. At most 20 colours. Strong contrast, readable at a glance.
>
> Plain flat magenta background (#ff00ff). No anti-aliasing, blur, gradients, dithering, ground shadow, scenery, text or watermark. No yellow and no glowing light. Original character design.

## Librarian

> Pixel art sprite of a single tiny game character: a village librarian, about 20. Long, loose brown hair with a soft fringe, large round glasses with thin berry-red frames and shiny pale blue lenses that hide her eyes completely, plum cardigan over a white blouse, long dark slate-violet skirt, dark boots, a green book with a cream label held in both hands against her body. Gentle and bright.
>
> Pose: standing still, facing the viewer, arms close to the body, feet together.
>
> Style: 16-bit Japanese RPG sprite, big rounded head, slim body, about two heads tall. The figure is only 16 pixels wide and 22 pixels tall, enlarged so every pixel is a large, crisp square on one even grid. The head and hair take up the top 12 rows; the body is narrower than the head, with slim arms and small feet. Each lens is three pixels wide and two tall, white where it shines; no eyes, no nose, almost no mouth. A one-pixel outline, black around the body and a dark shade of the hair's own colour around the hair. Flat colours, two or three shades per material, one small highlight on the hair, light from above. At most 20 colours. Strong contrast, readable at a glance.
>
> Plain flat magenta background (#ff00ff). No anti-aliasing, blur, gradients, dithering, ground shadow, scenery, text or watermark. No yellow and no glowing light. Original character design.

## Walking sheet

All frames are drawn by `art/characters.py`. `static/walk.js` uses them when a villager walks.

> Make a walking sprite sheet of the attached character. Keep the same design, colours, pixel size and proportions in every frame. Portrait image, 3:4, an even grid of 3 columns and 4 rows, one figure per cell, all the same size and in the same place in the cell, with wide empty space around each.
>
> Rows from top to bottom: facing the viewer, facing left, facing right, facing away. Columns from left to right: step with one foot, standing still, step with the other foot. In the two step columns the head sits one pixel lower. Whatever the character carries stays in the same hand.
>
> Plain flat magenta background (#ff00ff). No grid lines, labels, shadows, anti-aliasing or blur.

## The sheet the page expects

- PNG, 96 x 128, transparent background, not enlarged: the page enlarges it x2.
- 3 columns and 4 rows of 32 x 32 frames, in the order above.
- In the top middle frame, the figure fills x 8 to 23 and y 3 to 24, counting from 0. The page cuts off anything outside that box, so no tall hats or long poles.
- With only a standing figure, put it in the top middle frame and leave the rest empty.

Image tools rarely keep to an exact grid. Expect to shrink the result with nearest-neighbour, remove the magenta and fix some pixels by hand, mostly the eyes.

## Check before accepting

- [ ] You can tell them all apart at 32 x 44 px on the map.
- [ ] No lantern yellow: on the page it only ever means "needs you".
