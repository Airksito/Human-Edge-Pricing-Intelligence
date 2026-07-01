"""Generate Human Edge .ico assets from the HE monogram geometry.

The script uses only Python's standard library so build machines do not need
Pillow just to refresh the Windows icon.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SIZES = (16, 24, 32, 48, 64, 128, 256)
SUPERSAMPLE = 4

POLYGONS = (
    ((14, 19), (22, 19), (22, 45), (14, 49)),
    ((22, 32), (43, 18), (43, 28), (22, 42)),
    ((43, 19), (51, 19), (51, 49), (43, 49)),
    ((35, 19), (53, 19), (46, 26), (28, 26)),
    ((35, 30), (53, 30), (46, 37), (28, 37)),
    ((35, 42), (53, 42), (46, 49), (28, 49)),
)


def _inside_poly(x: float, y: float, poly: tuple[tuple[float, float], ...]) -> bool:
    inside = False
    j = len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def _inside_round_rect(x: float, y: float, left: float, top: float, right: float, bottom: float, radius: float) -> bool:
    if left + radius <= x <= right - radius and top <= y <= bottom:
        return True
    if top + radius <= y <= bottom - radius and left <= x <= right:
        return True
    cx = left + radius if x < left + radius else right - radius
    cy = top + radius if y < top + radius else bottom - radius
    return (x - cx) ** 2 + (y - cy) ** 2 <= radius**2


def _lerp(a: int, b: int, t: float) -> int:
    return round(a + (b - a) * t)


def _green_at(x: float, y: float) -> tuple[int, int, int, int]:
    t = max(0.0, min(1.0, (x + (64 - y)) / 128.0))
    dark = (3, 122, 53)
    bright = (2, 208, 91)
    mid = (5, 190, 80)
    if t < 0.6:
        u = t / 0.6
        rgb = tuple(_lerp(dark[i], mid[i], u) for i in range(3))
    else:
        u = (t - 0.6) / 0.4
        rgb = tuple(_lerp(mid[i], bright[i], u) for i in range(3))
    return (*rgb, 255)


def _card_at(x: float, y: float) -> tuple[int, int, int, int]:
    t = max(0.0, min(1.0, (x * 0.35 + y * 0.65) / 64.0))
    white = (255, 255, 255)
    cool = (238, 243, 248)
    return (*( _lerp(white[i], cool[i], t) for i in range(3)), 255)


def _sample(x: int, y: int, high: int) -> tuple[int, int, int, int]:
    ux = (x + 0.5) * 64.0 / high
    uy = (y + 0.5) * 64.0 / high
    if not _inside_round_rect(ux, uy, 3.0, 3.0, 61.0, 61.0, 13.0):
        return (255, 255, 255, 0)
    for poly in POLYGONS:
        if _inside_poly(ux, uy, poly):
            return _green_at(ux, uy)
    if not _inside_round_rect(ux, uy, 5.0, 5.0, 59.0, 59.0, 11.5):
        return (220, 228, 238, 255)
    return _card_at(ux, uy)


def _render(size: int) -> bytes:
    high = size * SUPERSAMPLE
    hi_pixels = [[_sample(x, y, high) for x in range(high)] for y in range(high)]
    out = bytearray()
    for y in range(size):
        out.append(0)
        for x in range(size):
            acc = [0, 0, 0, 0]
            for yy in range(y * SUPERSAMPLE, (y + 1) * SUPERSAMPLE):
                for xx in range(x * SUPERSAMPLE, (x + 1) * SUPERSAMPLE):
                    px = hi_pixels[yy][xx]
                    for i in range(4):
                        acc[i] += px[i]
            count = SUPERSAMPLE * SUPERSAMPLE
            out.extend(round(v / count) for v in acc)
    return bytes(out)


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)


def _png(size: int) -> bytes:
    raw = _render(size)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(raw, 9))
        + _chunk(b"IEND", b"")
    )


def _ico() -> bytes:
    pngs = [(size, _png(size)) for size in SIZES]
    header = bytearray(struct.pack("<HHH", 0, 1, len(pngs)))
    offset = 6 + 16 * len(pngs)
    bodies = bytearray()
    for size, payload in pngs:
        dim = 0 if size >= 256 else size
        header.extend(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(payload), offset))
        bodies.extend(payload)
        offset += len(payload)
    return bytes(header + bodies)


def main() -> None:
    data = _ico()
    (ROOT / "he.ico").write_bytes(data)
    (ROOT / "web" / "favicon.ico").write_bytes(data)
    print("Generated he.ico and web/favicon.ico")


if __name__ == "__main__":
    main()
