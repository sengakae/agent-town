"""Makes the desktop app's icon from the lamplighter. Run with: python art/icon.py"""
import struct
from pathlib import Path

from draw import COLOURS, png

SIZE = 32
SCALE = 8  # 256 pixels, the largest size Windows icons use
WALL = "2f4060ff"
CLEAR = "00000000"
CORNER = 3  # pixels cut off each corner

art = Path(__file__).parent
figure = [line[2:] for line in (art / "orchestrator-idle.txt").read_text().split()][:30]


def colour(x: int, y: int) -> str:
    from_corner = min(x, SIZE - 1 - x) + min(y, SIZE - 1 - y)
    if from_corner < CORNER:
        return CLEAR
    letter = figure[y - 2][x - 2] if 0 <= y - 2 < len(figure) and 0 <= x - 2 < len(figure[0]) else "."
    return WALL if letter == "." else COLOURS[letter]


picture = png([[colour(x, y) for x in range(SIZE)] for y in range(SIZE)], SCALE)
# An .ico with one picture: a file header, one entry (0 means 256 pixels), then the PNG itself.
header = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(picture), 22)
target = art.parent / "app" / "icons" / "icon.ico"
target.parent.mkdir(exist_ok=True)
target.write_bytes(header + picture)
print(f"Drew {target.name}")
