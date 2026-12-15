"""Generate PWA icons (PNG and SVG) with the standard library only."""

from __future__ import annotations

import struct
import zlib


def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _in_letter(x: float, y: float) -> bool:
    """A blocky 'P' inside the maskable safe zone, in 0..1 coordinates."""
    stem = 0.33 <= x <= 0.45 and 0.25 <= y <= 0.75
    top = 0.33 <= x <= 0.67 and 0.25 <= y <= 0.36
    mid = 0.33 <= x <= 0.67 and 0.46 <= y <= 0.57
    bowl = 0.56 <= x <= 0.67 and 0.25 <= y <= 0.57
    return stem or top or mid or bowl


def png_icon(size: int, background: str) -> bytes:
    bg = _hex(background)
    fg = (255, 255, 255)
    rows = bytearray()
    for j in range(size):
        rows.append(0)
        y = (j + 0.5) / size
        for i in range(size):
            rows.extend(fg if _in_letter((i + 0.5) / size, y) else bg)

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + chunk(b"IEND", b"")
    )


def svg_icon(background: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        f'<rect width="100" height="100" fill="{background}"/>'
        '<path fill="#fff" d="M33 25h34v32H45v18H33z"/>'
        f'<path fill="{background}" d="M45 36h11v10H45z"/></svg>'
    )
