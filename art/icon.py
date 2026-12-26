"""Makes the desktop app's icons from the lamplighter. Run with: python art/icon.py"""
import struct
from pathlib import Path

from draw import COLOURS, png

SIZE = 32
SCALE = 8  # 256 pixels, the largest size Windows icons use
WALL = "2f4060ff"
CLEAR = "00000000"
CORNER = 3  # pixels cut off each corner
LANTERN = "ffc44dff"
DOT_CENTRE = 23.5
DOT_RADIUS = 7

art = Path(__file__).parent
figure = [line[2:] for line in (art / "orchestrator-idle.txt").read_text().split()][:30]


def colour(x: int, y: int) -> str:
    from_corner = min(x, SIZE - 1 - x) + min(y, SIZE - 1 - y)
    if from_corner < CORNER:
        return CLEAR
    letter = figure[y - 2][x - 2] if 0 <= y - 2 < len(figure) and 0 <= x - 2 < len(figure[0]) else "."
    return WALL if letter == "." else COLOURS[letter]


def with_dot(x: int, y: int) -> str:
    """The same icon with a lit lantern in the corner: something needs you."""
    distance = (x - DOT_CENTRE) ** 2 + (y - DOT_CENTRE) ** 2
    if distance <= DOT_RADIUS**2:
        return LANTERN
    return COLOURS["K"] if distance <= (DOT_RADIUS + 1.5) ** 2 else colour(x, y)


def draw(pixel, scale: int) -> bytes:
    return png([[pixel(x, y) for x in range(SIZE)] for y in range(SIZE)], scale)


picture = draw(colour, SCALE)
# An .ico with one picture: a file header, one entry (0 means 256 pixels), then the PNG itself.
header = struct.pack("<HHH", 0, 1, 1) + struct.pack("<BBBBHHII", 0, 0, 0, 0, 1, 32, len(picture), 22)
target = art.parent / "app" / "icons" / "icon.ico"
target.parent.mkdir(exist_ok=True)
target.write_bytes(header + picture)
(target.parent / "icon.png").write_bytes(picture)  # Tauri asks for this one when building for macOS
(target.parent / "tray.png").write_bytes(draw(colour, 1))
(target.parent / "tray-waiting.png").write_bytes(draw(with_dot, 1))
# An .icns is a header and a list of pictures, each with a code for its size.
pictures = [(code, draw(colour, size // SIZE)) for code, size in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024))]
body = b"".join(code + struct.pack(">I", len(data) + 8) + data for code, data in pictures)
(target.parent / "icon.icns").write_bytes(b"icns" + struct.pack(">I", len(body) + 8) + body)
print("Drew icon.ico, icon.icns, icon.png, tray.png and tray-waiting.png")
