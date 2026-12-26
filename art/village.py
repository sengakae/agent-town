"""Draw the village map, pixel by pixel, into static/map.png. Run with: python art/village.py"""
import math
import random
from pathlib import Path

from draw import png

WIDTH, HEIGHT, SCALE = 480, 576, 3
OUTLINE = "1a2539"
DROP = 26  # height of the stone face between the upper and the lower village
# Each list runs from shadow to light. Lantern yellow is missing on purpose: it means "needs you".
GRASS = ["1d3637", "234041", "2a4a47", "335850", "4a7763"]
LEAF = ["16292f", "1c3a3c", "265049", "35665a", "4f8271"]
BLOSSOM = ["2c2944", "43395f", "5d4d7c", "7d6a9c", "a592bf"]
PINE = ["14262e", "19333a", "214443", "2e5951", "437464"]
STONE = ["2a3545", "3b4756", "4c5a66", "5f6d7a", "7a8794", "9ba8b6"]
WATER = ["223f5e", "2b4d70", "35608a", "5b82a8", "aebbd3"]
BLUE = ["28324f", "34446b", "46618c", "6783ad"]
RED = ["452d3d", "663a48", "8a4a55", "aa656d"]
WOOD = ["33262f", "4a3440", "623f42", "7a5145", "98694f", "b57b5c"]
PLASTER = ["565d72", "757c91", "959bae", "b4bac9"]
GLASS, SHINE = "aebbd3", "eef2fa"

# Where agents stand. The page places them by the same spots: see PLACES in static/app.js.
SQUARE, OBSERVATORY, WORKSHOP = (240, 228), (134, 131), (346, 298)

rng = random.Random(7)
canvas = [[GRASS[2]] * WIDTH for _ in range(HEIGHT)]
paving: dict[tuple[int, int], str] = {}  # every paved pixel, and which kind of paving
water: set[tuple[int, int]] = set()
things: list[tuple[int, dict]] = []  # (foot line, pixels), drawn from the back to the front


# --- helpers -------------------------------------------------------------------------------------

def speck(x, y, salt=0):
    """The same random number, 0 to 1, for the same pixel every time."""
    n = (x * 374761393 + y * 668265263 + salt * 2147483647) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 0xFFFF


def drift(x, y, size, salt=0):
    """Smooth random patches about `size` pixels across."""
    gx, gy = x / size, y / size
    x0, y0 = math.floor(gx), math.floor(gy)
    fx, fy = gx - x0, gy - y0
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    top = speck(x0, y0, salt) * (1 - fx) + speck(x0 + 1, y0, salt) * fx
    low = speck(x0, y0 + 1, salt) * (1 - fx) + speck(x0 + 1, y0 + 1, salt) * fx
    return top * (1 - fy) + low * fy


def tone(ramp, light):
    return ramp[max(0, min(len(ramp) - 1, int(light * len(ramp))))]


def inside(x, y):
    return 0 <= x < WIDTH and 0 <= y < HEIGHT


def dim(colour, by):
    return "".join(f"{int(int(colour[i:i + 2], 16) * by):02x}" for i in (0, 2, 4))


def box(pixels, x0, y0, x1, y1, colour):
    for y in range(y0, y1):
        for x in range(x0, x1):
            pixels[x, y] = colour


def curve(*points):
    """Points along a smooth line that passes through every given point."""
    padded = [points[0], *points, points[-1]]
    for a, b, c, d in zip(padded, padded[1:], padded[2:], padded[3:]):
        steps = int(math.dist(b, c))
        for i in range(steps):
            t = i / steps
            yield tuple(
                0.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t**2 + (3 * q - p - 3 * r + s) * t**3)
                for p, q, r, s in zip(a, b, c, d)
            )


def brush(line, radius):
    """Every pixel within `radius` of a line, with a slightly ragged edge."""
    found = set()
    for cx, cy in line:
        reach = radius + 2
        for y in range(int(cy) - reach, int(cy) + reach + 1):
            for x in range(int(cx) - reach, int(cx) + reach + 1):
                if inside(x, y) and math.hypot(x - cx, y - cy) < radius + 2 * drift(x, y, 6, 5) - 1:
                    found.add((x, y))
    return found


# --- ground --------------------------------------------------------------------------------------

def ledge(x):
    """The height of the drop between the upper and the lower village."""
    return int(354 + 6 * math.sin(x / 38) + 4 * math.sin(x / 17))


def lay_out():
    square, observatory, workshop = SQUARE, OBSERVATORY, WORKSHOP
    for line, radius in (
        (curve(square, (188, 172), observatory), 9),
        (curve(square, (290, 280), workshop), 9),
        (curve(square, (222, 300), (208, 354), (200, 420), (178, 490), (152, 575)), 11),
        (curve((200, 424), (290, 432), (372, 474), (479, 508)), 9),
        (curve((188, 236), (140, 262), (96, 268)), 5),
        (curve((196, 440), (150, 456), (108, 460)), 5),
        (curve((166, 520), (120, 552), (84, 556)), 5),
        (curve((290, 430), (292, 414)), 5),
        (curve((364, 468), (364, 428)), 5),
    ):
        paving.update(dict.fromkeys(brush(line, radius), "cobbles"))
    for (cx, cy), rx, ry in ((square, 62, 43), (observatory, 47, 31), (workshop, 47, 31)):
        for y in range(cy - ry, cy + ry + 1):
            for x in range(cx - rx, cx + rx + 1):
                if math.hypot((x - cx) / rx, (y - cy) / ry) < 1:
                    paving[x, y] = (cx, cy, rx, ry)
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if math.hypot((x - 452) / 140, (y - 48) / 124) < 0.94 + 0.12 * drift(x, y, 26, 3):
                water.add((x, y))
    water.update(brush(curve((440, 160), (424, 250), (446, 340), (424, 430), (440, 500), (424, 575)), 11))


def paint_ground():
    for y in range(HEIGHT):
        for x in range(WIDTH):
            if (x, y) in paving and (x, y) in water:
                canvas[y][x] = WOOD[0] if x % 6 == 0 else tone(WOOD[3:], speck(x // 6, 0, 9))
            elif (x, y) in paving:
                canvas[y][x] = paving_colour(x, y)
            elif (x, y) in water:
                canvas[y][x] = water_colour(x, y)
            else:
                canvas[y][x] = grass_colour(x, y)
    for x, y in list(paving):  # a soft edge where grass meets stone
        if (x, y) not in water and any((x + dx, y + dy) not in paving for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            canvas[y][x] = STONE[0] if speck(x, y, 2) < 0.7 else GRASS[1]


def grass_colour(x, y):
    if any((x + dx, y + dy) in water for dx, dy in ((0, 1), (0, 2), (1, 0), (-1, 0), (0, -1), (2, 0), (-2, 0))):
        return STONE[4] if speck(x, y, 8) < 0.25 else STONE[1 + (speck(x // 2, y // 2, 4) > 0.5)]
    light = 0.62 * drift(x, y, 46, 1) + 0.3 * drift(x, y, 9, 2) + 0.16 * speck(x, y)
    return tone(GRASS[:4], light * 1.06)


def water_colour(x, y):
    if y > 1 and ((x, y - 1) not in water or (x, y - 2) not in water):
        return OUTLINE
    if any((x + dx, y + dy) not in water and inside(x + dx, y + dy) for dx, dy in ((0, 1), (1, 0), (-1, 0))):
        return WATER[3]
    if y in range(ledge(x) - 2, ledge(x) + DROP) and x > 400:  # the stream falls over the ledge
        return WATER[4] if speck(x, y // 5, 6) > 0.45 else WATER[3]
    glint = speck(x // 7, y, 7)
    moonlit = abs(x - 408 - 5 * math.sin(y / 5)) < 7 and y < 130
    if glint > (0.62 if moonlit else 0.965):
        return WATER[4] if moonlit else WATER[3]
    return tone(WATER[:3], 0.7 * drift(x, y * 2, 34, 6) + 0.3 * drift(x, y * 4, 12, 7))


def paving_colour(x, y):
    kind = paving[x, y]
    if kind == "cobbles":
        return cobble_colour(x, y)
    cx, cy, rx, ry = kind
    dx, dy = (x - cx) / rx, (y - cy) / ry
    ring_at = math.hypot(dx, dy) * ry / 6
    ring = int(ring_at)
    slabs = max(6, int(ring * 6.5))
    slab_at = (math.atan2(dy, dx) / math.tau + 0.5) * slabs + ring * 0.5
    if ring_at - ring < 0.17 or slab_at % 1 < 0.12:
        return STONE[0]
    light = speck(ring * 31 + int(slab_at) % slabs, cx, 11)
    return tone(STONE[1:4], light * 0.9 + 0.15 * ((ring_at - ring) > 0.8))


def cobble_colour(x, y):
    nearest = []
    for gy in range(y // 6 - 1, y // 6 + 2):
        for gx in range(x // 7 - 1, x // 7 + 2):
            sx, sy = (gx + 0.2 + 0.6 * speck(gx, gy, 12)) * 7, (gy + 0.2 + 0.6 * speck(gx, gy, 13)) * 6
            nearest.append((math.hypot(x - sx, (y - sy) * 1.15), gx, gy, sx, sy))
    nearest.sort()
    if nearest[1][0] - nearest[0][0] < 1.0:
        return STONE[0]
    _, gx, gy, sx, sy = nearest[0]
    if x < sx - 1 and y < sy - 1:
        return STONE[4]
    return tone(STONE[1:4], speck(gx, gy, 14))


def paint_ledge():
    for x in range(WIDTH):
        top = ledge(x)
        for y in range(top, top + DROP):
            if (x, y) not in water:
                canvas[y][x] = ledge_colour(x, y - top, (x, y) in paving)
        for y in range(top + DROP, top + DROP + 7):
            if (x, y) not in water:
                canvas[y][x] = dim(canvas[y][x], 0.62)


def ledge_colour(x, depth, stairs):
    if stairs:
        return STONE[(5, 3, 3, 0)[depth % 4]]
    if depth < 3 + 3 * speck(x // 2, 0, 16):  # grass hangs over the edge
        return GRASS[4] if depth < 2 else GRASS[3]
    row = depth // 6
    along = x + row * 7
    if depth % 6 == 5 or along % 14 == 0:
        return OUTLINE
    light = 0.95 - 0.7 * depth / DROP + 0.3 * (speck(along // 14, row, 15) - 0.5) + 0.12 * (depth % 6 == 0)
    return tone(STONE[:5], light)


def paint_tufts():
    for _ in range(2600):
        x, y = rng.randrange(3, WIDTH - 3), rng.randrange(3, HEIGHT - 3)
        if any((x + dx, y + dy) in paving or (x + dx, y + dy) in water for dx in (-3, 0, 3) for dy in (-3, 0, 3)):
            continue
        if 0 <= y - ledge(x) < DROP + 4:
            continue
        if rng.random() < 0.8:
            for dx, dy in ((-1, -1), (0, 0), (1, -1)):
                canvas[y + dy][x + dx] = GRASS[4]
        else:
            petal = rng.choice([BLOSSOM[4], GLASS, RED[3]])
            canvas[y][x] = LEAF[3]
            canvas[y - 1][x] = petal


# --- things that stand on the ground ----------------------------------------------------------------

def stand(foot, pixels, shadow=0):
    if shadow:
        xs = [x for x, _ in pixels]
        mid, wide = (min(xs) + max(xs)) // 2, (max(xs) - min(xs)) // 2
        for y in range(foot - shadow, foot + shadow + 1):
            for x in range(mid - wide, mid + wide + shadow * 2):
                near = math.hypot((x - mid - shadow) / (wide + shadow), (y - foot) / (shadow + 0.5)) < 1
                if near and inside(x, y):
                    canvas[y][x] = dim(canvas[y][x], 0.66)
    things.append((foot, pixels))


def paint_things():
    for _, pixels in sorted(things, key=lambda thing: thing[0]):
        for x, y in pixels:
            for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if near not in pixels and inside(*near):
                    canvas[near[1]][near[0]] = OUTLINE
        for (x, y), colour in pixels.items():
            if inside(x, y):
                canvas[y][x] = colour


def tree(x, foot, size, ramp=LEAF):
    pixels = {}
    box(pixels, x - 2, foot - 8, x + 2, foot, WOOD[1])
    box(pixels, x - 2, foot - 8, x - 1, foot, WOOD[3])
    mid = foot - 5 - size
    lobes = [(0, 0, size)] + [
        (math.cos(a) * size * 0.62, math.sin(a) * size * 0.5, size * rng.uniform(0.5, 0.68))
        for a in (i * math.tau / 6 + rng.random() for i in range(6))
    ]
    for ox, oy, r in sorted(lobes, key=lambda lobe: lobe[1]):
        for py in range(int(-r), int(r) + 1):
            for px in range(int(-r), int(r) + 1):
                if math.hypot(px, py) > r:
                    continue
                at = (int(x + ox + px), int(mid + oy + py))
                light = 0.46 - (px * 0.3 + py * 0.42) / r + 0.28 * (speck(at[0] // 2, at[1] // 2, 20) - 0.5)
                light -= 0.18 * (oy + py) / size
                pixels[at] = tone(ramp, light)
    stand(foot, pixels, shadow=max(2, size // 4))


def pine(x, foot, tall):
    pixels = {}
    box(pixels, x - 1, foot - 5, x + 2, foot, WOOD[1])
    tier = max(6, tall // 5)
    for row in range(tall - 3):
        down = row / tall
        half = tall * 0.3 * down * (0.62 + 0.38 * (row % tier) / tier) + 1
        for px in range(-int(half), int(half) + 1):
            light = 0.52 - 0.38 * px / half + 0.3 * (speck(x + px, row, 21) - 0.5) - 0.3 * (row % tier > tier - 3)
            pixels[x + px, foot - tall + row] = tone(PINE, light)
    stand(foot, pixels, shadow=max(2, tall // 11))


def bricks(pixels, x0, y0, x1, y1, ramp=STONE, course=5, length=8):
    """A stone wall, lit from the left."""
    for y in range(y0, y1):
        for x in range(x0, x1):
            row = (y - y0) // course
            along = x - x0 + row * (length // 2)
            light = 0.78 - 0.55 * (x - x0) / (x1 - x0) + 0.22 * (speck(along // length, row + y0, 22) - 0.5)
            seam = (y - y0) % course == course - 1 or along % length == 0
            pixels[x, y] = tone(ramp[1:], light - 0.2 * seam)


def window(pixels, x, y, w=5, h=6):
    box(pixels, x - 1, y - 1, x + w + 1, y + h + 1, WOOD[1])
    box(pixels, x, y, x + w, y + h, GLASS)
    box(pixels, x, y, x + w // 2, y + h // 2, SHINE)
    box(pixels, x + w // 2, y, x + w // 2 + 1, y + h, WOOD[1])


def roof(pixels, mid, top, bottom, half_top, half_bottom, ramp):
    tall = bottom - top
    for y in range(top, bottom):
        down = (y - top) / tall
        half = int(half_top + (half_bottom - half_top) * down)
        for x in range(mid - half, mid + half):
            row = (y - top) // 4
            tile = (x + row * 3) % 6 == 0
            edge = (y - top) % 4 == 3
            light = 0.86 - 0.42 * (x - mid + half) / (2 * half) - 0.16 * down - 0.24 * (tile or edge)
            pixels[x, y] = tone(ramp, light + 0.12 * (speck((x + row * 3) // 6, row, 23) - 0.5))
        if y < top + 2:
            box(pixels, mid - half, y, mid + half, y + 1, ramp[3])
    box(pixels, mid - half_bottom, bottom - 1, mid + half_bottom, bottom, ramp[0])


def chimney(pixels, x, top, bottom):
    bricks(pixels, x, top, x + 7, bottom, course=3, length=4)
    box(pixels, x - 1, top - 2, x + 8, top, STONE[4])


def cottage(mid, foot, half=19, ramp=BLUE, chimney_side=1):
    pixels = {}
    wall = foot - 19
    chimney(pixels, mid + chimney_side * (half - 8) - 3, wall - 25, wall - 8)
    for y in range(wall, foot):
        for x in range(mid - half, mid + half):
            light = 0.92 - 0.5 * (x - mid + half) / (2 * half) - 0.3 * (y < wall + 4)
            pixels[x, y] = tone(PLASTER, light)
    for x in (mid - half, mid - 7, mid + 6, mid + half - 2):
        box(pixels, x, wall, x + 2, foot, WOOD[2])
    box(pixels, mid - half, foot - 3, mid + half, foot, STONE[2])
    box(pixels, mid - 4, foot - 13, mid + 5, foot, WOOD[1])
    box(pixels, mid - 3, foot - 12, mid + 4, foot, WOOD[3])
    box(pixels, mid, foot - 12, mid + 1, foot, WOOD[2])
    pixels[mid + 2, foot - 6] = GLASS
    for x in (mid - half + 4, mid + half - 9):
        window(pixels, x, foot - 13)
        box(pixels, x - 1, foot - 6, x + 6, foot - 4, LEAF[2])
        for dx in (0, 2, 4):
            pixels[x + dx, foot - 6] = RED[3]
    roof(pixels, mid, wall - 18, wall + 3, half - 6, half + 4, ramp)
    stand(foot, pixels, shadow=4)


def clock_tower(mid, foot):
    pixels = {}
    top = foot - 66
    bricks(pixels, mid - 15, top, mid + 15, foot)
    box(pixels, mid - 18, foot - 5, mid + 18, foot, STONE[3])
    box(pixels, mid - 18, foot - 5, mid + 18, foot - 4, STONE[5])
    for y in range(foot - 20, foot):  # arched door
        for x in range(mid - 6, mid + 7):
            if y > foot - 14 or math.hypot(x - mid, y - foot + 14) < 6.5:
                edge = abs(x - mid) == 6 or (y <= foot - 14 and math.hypot(x - mid, y - foot + 14) > 5.2)
                pixels[x, y] = STONE[5] if edge else WOOD[1] if (x - mid) % 4 == 0 else WOOD[3]
    for y in (foot - 34, foot - 52):
        window(pixels, mid - 2, y, 4, 9)
    bricks(pixels, mid - 18, top - 28, mid + 18, top)
    for y in (top - 30, top - 2):
        box(pixels, mid - 20, y, mid + 20, y + 3, STONE[4])
        box(pixels, mid - 20, y, mid + 20, y + 1, STONE[5])
    clock_face(pixels, mid, top - 14)
    roof(pixels, mid, top - 64, top - 29, 1, 23, BLUE)
    box(pixels, mid, top - 74, mid + 1, top - 63, STONE[4])
    box(pixels, mid + 1, top - 73, mid + 8, top - 69, RED[2])
    stand(foot, pixels, shadow=6)


def clock_face(pixels, mid, cy):
    for y in range(cy - 11, cy + 12):
        for x in range(mid - 11, mid + 12):
            away = math.hypot(x - mid, y - cy)
            if away < 11:
                pixels[x, y] = WOOD[1] if away > 9 else GLASS if away > 7.6 or x > mid + 3 else SHINE
    for dx, dy in ((0, -8), (0, 8), (8, 0), (-8, 0)):
        pixels[mid + dx, cy + dy] = OUTLINE
    for i in range(6):
        pixels[mid, cy - i] = OUTLINE
        if i < 5:
            pixels[mid + i, cy + i // 2] = OUTLINE


def observatory(mid, foot):
    pixels = {}
    r = 29
    for y in range(foot - 30, foot):
        for x in range(mid - r, mid + r):
            bulge = 5 * math.sqrt(max(0, 1 - ((x - mid) / r) ** 2))
            if y >= foot - 5 + bulge:
                continue
            row, along = (y - foot + 30) // 5, x - mid + r + ((y - foot + 30) // 5) * 5
            seam = (y - foot + 30) % 5 == 4 or along % 10 == 0
            light = 0.95 - abs((x - mid + 9) / r) * 0.62 - 0.17 * seam + 0.16 * (speck(along // 10, row, 24) - 0.5)
            pixels[x, y] = tone(STONE[1:], light)
    dome = foot - 31
    shell = {}  # the dome's own pixels
    for y in range(dome - r, dome + 1):
        for x in range(mid - r - 1, mid + r + 1):
            away = math.hypot(x - mid, y - dome)
            if away <= r + 0.5:
                rib = abs((x - mid) / max(1, math.sqrt(max(1, r * r - (y - dome) ** 2)))) * 4 % 1 < 0.12
                light = 0.62 - (0.36 * (x - mid) + 0.4 * (y - dome + 12)) / r - 0.2 * rib
                shell[x, y] = tone(BLUE, light)
    pixels.update(shell)
    for y in range(dome - r + 1, dome - 5):  # the open slit
        lean = mid + 6 + (y - dome + r) // 6
        box(pixels, lean, y, lean + 7, y + 1, OUTLINE)
    telescope(pixels, (mid + 8, dome - 12), (mid + 26, dome - 32))
    for (x, y), colour in shell.items():  # the dome left of the slit stays in front of the telescope
        if x < mid + 6 + (y - dome + r) // 6:
            pixels[x, y] = colour
    box(pixels, mid - r - 2, dome, mid + r + 2, dome + 3, STONE[4])
    box(pixels, mid - r - 2, dome, mid + r + 2, dome + 1, STONE[5])
    box(pixels, mid - 6, foot - 17, mid + 6, foot - 1, STONE[5])
    box(pixels, mid - 5, foot - 16, mid + 5, foot, WOOD[3])
    box(pixels, mid, foot - 16, mid + 1, foot, WOOD[1])
    for x in (mid - 20, mid + 14):
        window(pixels, x, foot - 20, 5, 8)
    stand(foot, pixels, shadow=6)


def telescope(pixels, start, end, narrow=4, wide=10, face=0.6):
    """A cone from `start` in the dome to `end`, tipped towards us so its lens shows as an ellipse
    `face` times as deep as it is wide."""
    length = math.dist(start, end)
    ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
    pad = wide + 2
    for y in range(min(start[1], end[1]) - pad, max(start[1], end[1]) + pad):
        for x in range(min(start[0], end[0]) - pad, max(start[0], end[0]) + pad):
            along = (x - start[0]) * ux + (y - start[1]) * uy
            across = (y - start[1]) * ux - (x - start[0]) * uy  # below zero: the side the light falls on
            lens = math.hypot((along - length) / (wide * face), across / wide)
            if lens <= 1:
                glint = math.hypot((along - length + 0.2 * wide * face) / 1.6, (across + 0.35 * wide) / 2.2)
                if lens > 0.75:
                    pixels[x, y] = OUTLINE if lens > 0.88 or across > 0 else STONE[3]
                elif glint <= 1:
                    pixels[x, y] = SHINE
                else:
                    pixels[x, y] = tone(WATER, 0.75 - 0.5 * (across / wide + 0.6))
                continue
            reach = narrow + (wide - narrow) * along / length
            if not 0 <= along <= length or abs(across) > reach:
                continue
            if abs(across) > reach - 1:  # the tube's edges
                pixels[x, y] = OUTLINE if across > 0 else STONE[2]
            else:
                pixels[x, y] = tone(STONE[1:], 0.6 - 0.45 * across / reach)


def workshop(mid, foot):
    pixels = {}
    half, wall = 34, foot - 27
    chimney(pixels, mid + 17, wall - 36, wall - 6)
    for y in range(wall, foot):
        for x in range(mid - half, mid + half):
            light = 0.85 - 0.42 * (x - mid + half) / (2 * half) - 0.25 * (y < wall + 4) - 0.2 * ((x - mid) % 6 == 0)
            pixels[x, y] = tone(WOOD[1:], light + 0.14 * (speck((x - mid) // 6, 1, 25) - 0.5))
    box(pixels, mid - half, foot - 4, mid + half, foot, STONE[2])
    box(pixels, mid - 13, foot - 22, mid + 13, foot, WOOD[5])
    box(pixels, mid - 11, foot - 20, mid + 11, foot, OUTLINE)  # the open door
    box(pixels, mid - 8, foot - 7, mid + 7, foot - 5, WOOD[4])  # a bench inside
    box(pixels, mid - 6, foot - 5, mid - 4, foot, WOOD[2])
    box(pixels, mid + 3, foot - 5, mid + 5, foot, WOOD[2])
    for i, x in enumerate((mid - 7, mid - 1, mid + 5)):  # tools on the wall
        box(pixels, x, foot - 17, x + 1, foot - 11, WOOD[4])
        box(pixels, x - 1, foot - 17, x + 2, foot - 15 + i % 2, STONE[4])
    for x in (mid - 28, mid + 19):
        window(pixels, x, foot - 18, 8, 8)
    roof(pixels, mid, wall - 26, wall + 3, half - 9, half + 5, RED)
    stand(foot, pixels, shadow=5)


def lamp_post(x, foot):
    """Unlit, like every lantern until somebody needs the user."""
    pixels = {}
    box(pixels, x, foot - 16, x + 2, foot, STONE[1])
    box(pixels, x - 1, foot - 2, x + 3, foot, STONE[2])
    box(pixels, x - 2, foot - 22, x + 4, foot - 16, STONE[2])
    box(pixels, x - 1, foot - 21, x + 3, foot - 17, WATER[0])
    pixels[x - 1, foot - 21] = GLASS
    box(pixels, x - 1, foot - 24, x + 3, foot - 22, STONE[3])
    stand(foot, pixels, shadow=2)


def stall(mid, foot):
    pixels = {}
    box(pixels, mid - 15, foot - 20, mid - 13, foot, WOOD[3])
    box(pixels, mid + 13, foot - 20, mid + 15, foot, WOOD[2])
    box(pixels, mid - 13, foot - 18, mid + 13, foot - 9, OUTLINE)
    box(pixels, mid - 15, foot - 9, mid + 15, foot - 1, WOOD[3])
    box(pixels, mid - 15, foot - 9, mid + 15, foot - 7, WOOD[5])
    for i in range(6):
        box(pixels, mid - 12 + i * 4, foot - 12, mid - 9 + i * 4, foot - 9, (RED[3], LEAF[4], BLOSSOM[3])[i % 3])
    for x in range(mid - 18, mid + 18):
        stripe = (x - mid + 18) // 6 % 2
        for y in range(foot - 29, foot - 17 + ((x - mid + 18) % 6 in (2, 3))):
            pixels[x, y] = (PLASTER[3] if y < foot - 20 else PLASTER[1]) if stripe else RED[2 if y < foot - 20 else 1]
    stand(foot, pixels, shadow=3)


def well(mid, foot):
    pixels = {}
    bricks(pixels, mid - 9, foot - 9, mid + 9, foot, course=3, length=5)
    box(pixels, mid - 10, foot - 11, mid + 10, foot - 8, STONE[4])
    box(pixels, mid - 7, foot - 10, mid + 7, foot - 8, WATER[0])
    for x in (mid - 8, mid + 6):
        box(pixels, x, foot - 23, x + 2, foot - 10, WOOD[3])
    box(pixels, mid, foot - 22, mid + 1, foot - 14, PLASTER[1])
    box(pixels, mid - 2, foot - 15, mid + 3, foot - 11, WOOD[4])
    roof(pixels, mid, foot - 31, foot - 21, 5, 13, RED)
    stand(foot, pixels, shadow=3)


def garden(x0, y0, x1, y1):
    for y in range(y0, y1):
        for x in range(x0, x1):
            canvas[y][x] = WOOD[0] if (y - y0) % 8 < 3 else tone(WOOD[1:3], speck(x, y, 30))
    for row, y in enumerate(range(y0 + 7, y1 - 2, 8)):
        for x in range(x0 + 5, x1 - 4, 7):
            kind = row % 3
            for dx, dy, light in ((0, -2, 4), (-1, -1, 3), (0, -1, 4), (1, -1, 3), (-2, 0, 2), (0, 0, 2), (2, 0, 2)):
                canvas[y + dy][x + dx] = LEAF[light]
            if kind == 1:
                canvas[y - 2][x] = RED[3]
            elif kind == 2:
                canvas[y - 2][x] = canvas[y - 1][x + 1] = BLOSSOM[4]
    for y in (y0 - 2, y1 + 3):
        fence = {}
        for x in range(x0 - 3, x1 + 3):
            if y > y1 and abs(x - (x0 + x1) // 2) < 7:
                continue  # the gate
            for up in (3, 6):
                fence[x, y - up] = WOOD[3]
            if (x - x0) % 8 in (0, 1):
                box(fence, x, y - 9, x + 1, y, WOOD[4 + (x - x0) % 8 % 2])
        stand(y, fence)
    for x in (x0 - 4, x1 + 2):
        side = {}
        box(side, x, y0 - 8, x + 2, y1 + 2, WOOD[2])
        stand(y1, side)


def crate(x, foot, size=8):
    pixels = {}
    box(pixels, x, foot - size, x + size, foot, WOOD[2])
    box(pixels, x + 1, foot - size + 1, x + size - 1, foot - 1, WOOD[4])
    for i in range(1, size - 1):
        pixels[x + i, foot - 1 - i] = WOOD[2]
    stand(foot, pixels, shadow=2)


def logs(x, foot):
    pixels = {}
    for ox, oy in ((0, 0), (8, 0), (16, 0), (4, -7), (12, -7)):
        for py in range(-4, 4):
            for px in range(-4, 4):
                away = math.hypot(px + 0.5, py + 0.5)
                if away < 4.2:
                    pixels[x + ox + px, foot + oy + py - 4] = WOOD[2] if away > 3 else WOOD[5] if away > 1.5 else WOOD[4]
    stand(foot, pixels, shadow=2)


def rowing_boat(x, y):
    pixels = {}
    for row, (left, right) in enumerate(((0, 26), (1, 25), (2, 24), (4, 22), (6, 20))):
        box(pixels, x + left, y + row, x + right, y + row + 1, WOOD[5 - row] if row else WOOD[5])
    box(pixels, x + 3, y, x + 23, y + 1, WOOD[0])
    box(pixels, x + 11, y - 1, x + 15, y + 2, WOOD[4])
    stand(y + 5, pixels)


def jetty(x0, x1, y):
    pixels = {}
    for x in range(x0, x1):
        box(pixels, x, y, x + 1, y + 8, WOOD[1] if (x - x0) % 5 == 0 else tone(WOOD[3:], speck((x - x0) // 5, y, 31)))
    for x in range(x0 + 14, x1, 14):
        box(pixels, x, y + 8, x + 2, y + 13, WOOD[1])
        box(pixels, x, y - 5, x + 2, y + 1, WOOD[4])
    stand(y, pixels)


def bridge_rails():
    deck = [at for at in paving if at in water]
    for x_side in (min, max):
        rail = {}
        for x in range(min(x for x, _ in deck) - 3, max(x for x, _ in deck) + 4):
            near = [y for px, y in deck if abs(px - x) <= 3]
            y = x_side(near)
            box(rail, x, y - 7, x + 1, y - 5, WOOD[4])
            if x % 9 < 2:
                box(rail, x, y - 9, x + 1, y + 1, WOOD[5])
        stand(max(y for _, y in rail), rail)


# --- planting ------------------------------------------------------------------------------------

BUILT = [  # left, top, right, bottom: nothing grows here
    (92, 20, 180, 100), (212, 40, 270, 196), (296, 180, 402, 268), (60, 208, 118, 276), (76, 396, 132, 464),
    (262, 370, 318, 424), (336, 366, 392, 432), (50, 500, 110, 562), (222, 478, 322, 566), (142, 206, 186, 250),
    (138, 290, 176, 344), (318, 96, 400, 134), (326, 508, 392, 566),
    (87, 100, 181, 162), (178, 185, 302, 271), (299, 267, 393, 329),  # the three clearings
]
TREE_ROOM = 34  # a tree standing this far below something would still hide it


def free(x, foot, room):
    if any(left - room < x < right + room and top < foot < bottom + TREE_ROOM for left, top, right, bottom in BUILT):
        return False
    if any(-3 < foot - ledge(at) < DROP + 30 for at in (x - room, x, x + room)):
        return False
    return not any(
        (x + dx, foot + dy) in paving or (x + dx, foot + dy) in water
        for dx in range(-room, room + 1, 3) for dy in range(-27, 7, 3)
    )


def plant():
    planted = []
    for _ in range(9000):
        x, foot = rng.randrange(-6, WIDTH + 6), rng.randrange(14, HEIGHT + 22)
        edge = min(x / 66, foot / 58, max(0, HEIGHT + 20 - foot) / 24, (WIDTH - x) / 34)
        wild = edge < 1
        room = 10 if wild else 15
        if not wild and rng.random() > 0.05:
            continue
        if not free(x, foot, room) or any(math.hypot(x - px, (foot - py) * 1.5) < room + 3 for px, py in planted):
            continue
        planted.append((x, foot))
        kind = rng.random()
        if wild and kind < 0.6:
            pine(x, foot, rng.randrange(30, 46))
        elif kind < 0.92:
            tree(x, foot, rng.randrange(9, 14))
        else:
            tree(x, foot, rng.randrange(9, 12), BLOSSOM)


def scatter():
    """Bushes and rocks, to break up the open grass."""
    for _ in range(420):
        x, y = rng.randrange(20, WIDTH - 20), rng.randrange(70, HEIGHT - 8)
        if any((x + dx, y + dy) in paving or (x + dx, y + dy) in water for dx in (-9, 0, 9) for dy in (-9, 0, 4)):
            continue
        if any(left - 4 < x < right + 4 and top < y < bottom + 6 for left, top, right, bottom in BUILT):
            continue
        if -4 < y - ledge(x) < DROP + 8 or rng.random() < 0.72:
            continue
        pixels = {}
        ramp, size = (STONE[1:], rng.uniform(3, 5)) if rng.random() < 0.4 else (LEAF, rng.uniform(4, 7))
        for py in range(-7, 1):
            for px in range(-9, 10):
                if math.hypot(px / 1.4, py + size * 0.4) < size * 0.8:
                    light = 0.55 - (px * 0.3 + (py + 3) * 0.5) / size / 1.3 + 0.2 * (speck(x + px, y + py, 40) - 0.5)
                    pixels[x + px, y + py] = tone(ramp, light)
        stand(y, pixels, shadow=2)


def build():
    clock_tower(SQUARE[0], 190)
    observatory(OBSERVATORY[0], 96)
    workshop(WORKSHOP[0] + 2, 262)
    cottage(90, 268, 20, RED)
    cottage(104, 460, 19, BLUE, -1)
    cottage(292, 420, 20, RED, -1)
    cottage(364, 430, 18, BLUE)
    cottage(80, 556, 20, BLUE)
    cottage(358, 560, 21, RED)
    stall(162, 246)
    well(157, 340)
    garden(232, 492, 312, 552)
    logs(394, 292)
    crate(300, 266)
    crate(309, 268, 7)
    crate(184, 244, 7)
    jetty(318, 356, 112)
    rowing_boat(362, 122)
    bridge_rails()
    for x, foot in (
        (184, 206), (297, 206), (186, 268), (294, 270), (92, 116), (177, 118), (301, 318), (392, 318),
        (234, 332), (186, 404), (152, 506), (252, 418), (330, 436), (396, 470),
    ):
        lamp_post(x, foot)


if __name__ == "__main__":
    lay_out()
    paint_ground()
    paint_ledge()
    paint_tufts()
    build()
    plant()
    scatter()
    paint_things()
    target = Path(__file__).parent.parent / "static" / "map.png"
    target.write_bytes(png([[colour + "ff" for colour in row] for row in canvas], SCALE))
    print(f"Drew {target.name}")
