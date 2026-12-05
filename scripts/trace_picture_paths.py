"""Trace the painted arrows of a picture into paths a spark can travel.

The World page's Minne picture (public/images/guide/affection.jpg) has glowing
choice lines; app/create/world/PathSparks.tsx sends a faint spark along them.
This script finds those lines in the picture itself: for every arrow, given its
tail, a few waypoints where lines cross, and its head (in the picture's own
pixels), it follows the brightest route between them - a pixel on a painted
line is cheap, the dark ground between lines dear - smooths it and writes the
points to app/create/world/affectionPaths.ts.

Run it again after the picture changes (and move the waypoints to the new
lines):

    .venv/bin/python scripts/trace_picture_paths.py [--check out.png]

--check also draws every traced path over the picture (tail green, head red),
to see that each one sits on its line.
"""

from __future__ import annotations

import argparse
import heapq
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
PICTURE = ROOT / "public/images/guide/affection.jpg"
OUTPUT = ROOT / "app/create/world/affectionPaths.ts"

# Every arrow from its tail to its head, through the given points; where lines
# meet, the spark leaves from the meeting point. Picture pixels (1000 x 878).
ARROWS: list[list[tuple[int, int]]] = [
    [(2, 248), (130, 183)],                               # Roots up to the Forgotten Tower
    [(284, 242), (233, 212)],                             # to the Forgotten Tower
    [(284, 242), (300, 268), (290, 293)],                 # from the Forgotten Tower down
    [(322, 437), (315, 350), (380, 305), (450, 245), (580, 252), (620, 272)],  # Veiled Path to the Inn
    [(442, 246), (415, 189)],                             # to the Etheric Gate
    [(580, 252), (605, 201)],                             # to the Etheric Gate, right
    [(818, 184), (692, 226)],                             # Stormward Path down to the Inn
    [(818, 184), (845, 157)],                             # up to the Stormward Path
    [(818, 184), (887, 222)],                             # Stormward Path to the east
    [(999, 283), (895, 290)],                             # from the east to the Inn
    [(867, 355), (925, 401)],                             # the Inn to the Trial
    [(782, 368), (848, 418)],                             # the Inn into the Driving Rain
    [(885, 545), (990, 497)],                             # up to the Trial
    [(885, 545), (845, 441)],                             # up into the Driving Rain
    [(885, 545), (798, 610), (958, 625)],                 # Desperation
    [(785, 578), (585, 607)],                             # the Driving Rain to Love & Destiny
    [(243, 640), (300, 606), (482, 623), (540, 672), (642, 778)],  # past Love & Destiny to the Path of Blood
    [(512, 616), (582, 670), (505, 800), (620, 836)],     # Temptation
    [(660, 824), (695, 791)],                             # to the Path of Blood
    [(700, 877), (757, 780)],                             # to the Path of Blood, from below
    [(3, 550), (143, 659)],                               # the Temporary Camp to the Door of Regret
    [(240, 640), (150, 590)],                             # to the Temporary Camp
    [(240, 640), (200, 674)],                             # to the Door of Regret
    [(94, 433), (2, 452)],                                # Thirst, to the west
    [(262, 461), (220, 425)],                             # to the Veiled Path
    [(262, 461), (318, 515)],                             # the Veiled Path to Love & Destiny
]

MARGIN = 40          # search this far around an arrow's points
SNAP = 6             # a given point moves to the brightest pixel this near
STEP = 6             # one point every STEP pixels along a path
SMOOTH = 9           # moving average over this many pixels


def line_strength(picture: Image.Image) -> np.ndarray:
    """0..1 per pixel: how much brighter it is than its surroundings."""
    value = np.asarray(picture.convert("RGB")).max(axis=2).astype(float) / 255
    ground = np.asarray(
        Image.fromarray((value * 255).astype("uint8")).filter(ImageFilter.BoxBlur(9))
    ).astype(float) / 255
    lit = np.clip((value - ground - 0.04) / 0.2, 0, 1)
    return lit * (value > 0.35)


def cheapest_route(strength: np.ndarray, start: tuple[int, int], end: tuple[int, int],
                   box: tuple[int, int, int, int]) -> list[tuple[int, int]]:
    """Dijkstra over the pixels of box (x0, y0, x1, y1), 8 neighbours."""
    x0, y0, x1, y1 = box
    cost = 1 + 60 * (1 - strength[y0:y1, x0:x1]) ** 2
    h, w = cost.shape
    sx, sy = start[0] - x0, start[1] - y0
    ex, ey = end[0] - x0, end[1] - y0
    dist = np.full((h, w), np.inf)
    came = np.full((h, w, 2), -1, dtype=int)
    dist[sy, sx] = 0
    queue = [(0.0, sx, sy)]
    while queue:
        d, x, y = heapq.heappop(queue)
        if (x, y) == (ex, ey):
            break
        if d > dist[y, x]:
            continue
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if dx == dy == 0:
                    continue
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    nd = d + cost[ny, nx] * (1.4142 if dx and dy else 1)
                    if nd < dist[ny, nx]:
                        dist[ny, nx] = nd
                        came[ny, nx] = (x, y)
                        heapq.heappush(queue, (nd, nx, ny))
    route = [(ex, ey)]
    while route[-1] != (sx, sy):
        x, y = route[-1]
        px, py = came[y, x]
        if px < 0:
            raise ValueError(f"no route from {start} to {end}")
        route.append((int(px), int(py)))
    return [(x + x0, y + y0) for x, y in reversed(route)]


def snap(strength: np.ndarray, point: tuple[int, int]) -> tuple[int, int]:
    """The brightest pixel within SNAP of point, so a point read off the picture
    by eye lands on its line."""
    h, w = strength.shape
    x, y = point
    x0, y0 = max(0, x - SNAP), max(0, y - SNAP)
    patch = strength[y0:min(h, y + SNAP + 1), x0:min(w, x + SNAP + 1)]
    if patch.max() == 0:
        return point
    py, px = np.unravel_index(np.argmax(patch), patch.shape)
    return int(px + x0), int(py + y0)


def trace(strength: np.ndarray, points: list[tuple[int, int]]) -> list[tuple[float, float]]:
    h, w = strength.shape
    points = [snap(strength, p) for p in points]
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    box = (max(0, min(xs) - MARGIN), max(0, min(ys) - MARGIN),
           min(w, max(xs) + MARGIN + 1), min(h, max(ys) + MARGIN + 1))
    pixels: list[tuple[int, int]] = []
    for a, b in zip(points, points[1:]):
        part = cheapest_route(strength, a, b, box)
        pixels.extend(part if not pixels else part[1:])
    # Smooth the pixel steps away, keeping both ends where they are.
    arr = np.array(pixels, dtype=float)
    half = SMOOTH // 2
    padded = np.vstack([np.repeat(arr[:1], half, 0), arr, np.repeat(arr[-1:], half, 0)])
    kernel = np.ones(SMOOTH) / SMOOTH
    smooth = np.column_stack([np.convolve(padded[:, i], kernel, mode="valid") for i in (0, 1)])
    smooth[0], smooth[-1] = arr[0], arr[-1]
    # One point every STEP pixels along the way.
    seg = np.hypot(*np.diff(smooth, axis=0).T)
    along = np.concatenate([[0], np.cumsum(seg)])
    marks = np.append(np.arange(0, along[-1], STEP), along[-1])
    return list(zip(np.interp(marks, along, smooth[:, 0]), np.interp(marks, along, smooth[:, 1])))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", type=Path, help="also draw the paths over the picture into this PNG")
    args = parser.parse_args()

    picture = Image.open(PICTURE)
    strength = line_strength(picture)
    paths = [trace(strength, arrow) for arrow in ARROWS]

    rows = ",\n".join(
        "  [" + ", ".join(f"{round(x)}, {round(y)}" for x, y in path) + "]" for path in paths
    )
    OUTPUT.write_text(
        "// Made by scripts/trace_picture_paths.py from public/images/guide/affection.jpg -\n"
        "// run it again after the picture changes, don't edit by hand. Each arrow from\n"
        "// tail to head as x, y pairs in the picture's pixels.\n"
        f"export const AFFECTION_SIZE = {{ width: {picture.width}, height: {picture.height} }};\n\n"
        f"export const AFFECTION_PATHS: number[][] = [\n{rows},\n];\n"
    )
    print(f"{len(paths)} paths -> {OUTPUT.relative_to(ROOT)}")

    if args.check:
        check = picture.convert("RGB").point(lambda v: int(v * 0.55))
        draw = ImageDraw.Draw(check)
        for path in paths:
            draw.line(path, fill=(255, 40, 40), width=2)
            (sx, sy), (ex, ey) = path[0], path[-1]
            draw.ellipse((sx - 4, sy - 4, sx + 4, sy + 4), fill=(40, 255, 40))
            draw.ellipse((ex - 4, ey - 4, ex + 4, ey + 4), fill=(255, 0, 0))
        check.save(args.check)
        print(f"check -> {args.check}")


if __name__ == "__main__":
    main()
