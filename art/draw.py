"""Turn each pixel grid in this folder (one letter per pixel) into a PNG. Run with: python art/draw.py"""
import struct
import zlib
from pathlib import Path

SCALE = 4
COLOURS = {
    ".": "00000000",  # see-through
    "K": "1a2539ff",  # outline
    "N": "22304aff",  # night
    "B": "2f4060ff",  # coat in shadow, unlit glass
    "L": "46618cff",  # coat
    "g": "7a8794ff",  # stone, metal
    "m": "aebbd3ff",  # moonlight
    "D": "4a3440ff",  # dark wood
    "T": "7a5145ff",  # wood, leather
    "b": "b57b5cff",  # light wood, skin in shadow
    "F": "e0ad8aff",  # skin
    "M": "8a4a55ff",  # muted red cloth
}


def png(rows: list[list[str]], scale: int) -> bytes:
    """A picture from rows of RRGGBBAA colours, each pixel enlarged to scale x scale."""
    if len({len(row) for row in rows}) != 1:
        raise ValueError("every row must be the same length")
    lines = [b"\0" + b"".join(bytes.fromhex(pixel) * scale for pixel in row) for row in rows]
    size = struct.pack(">IIBBBBB", len(rows[0]) * scale, len(rows) * scale, 8, 6, 0, 0, 0)
    pixels = zlib.compress(b"".join(line * scale for line in lines), 9)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", size) + _chunk(b"IDAT", pixels) + _chunk(b"IEND", b"")


def _chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


if __name__ == "__main__":
    for grid in sorted(Path(__file__).parent.glob("*.txt")):
        rows = [[COLOURS[letter] for letter in line] for line in grid.read_text().split()]
        grid.with_suffix(".png").write_bytes(png(rows, SCALE))
        print(f"Drew {grid.stem}.png")
