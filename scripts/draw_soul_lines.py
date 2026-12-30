"""Draw the soul page's lines: rusted, thorny vines of iron between the ten
places (ARCHITECTURE.md "The look of the soul page with runes").

It writes, into public/images/character/soul/:

- web.webp: the whole page, every line dark and dead, with the ten rings and
  the two small circles at the crossroads;
- one picture for each line and circle with its rust awake, laid exactly over
  the dark one once runes are bound at both its ends;

and app/main/welcome/character-preview/soul/lineBoxes.generated.ts, where on
the page each of those pictures lies.

A line is a row of balls stamped into a height field along a wandering path,
then lit from the upper left and coloured with rust. The same numbers always
give the same picture. Two vines wound around each other are one line, drawn
between the places that share two (`runeLines` in backend/data/skill-checks.json).

    python scripts/draw_soul_lines.py     (about 10 seconds; needs numpy, scipy and Pillow)

LINES and PLACES are in pixels of the page, 866 x 1493; tests/test_skill_checks.py
compares both with app/main/welcome/character-preview/chakras.ts.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT = Path(__file__).resolve().parent.parent
PICTURES = ROOT / "public/images/character/soul"
BOXES = ROOT / "app/main/welcome/character-preview/soul/lineBoxes.generated.ts"

WIDTH, HEIGHT = 866, 1493
SCALE = 2  # drawn twice as large, then halved: smooth edges
W, H = WIDTH * SCALE, HEIGHT * SCALE
STEP = 0.7  # between two balls of a line
SEED = 5

# Each line's name, after the places it joins (numbered as in chakras.ts), and its path. place_1 to place_4 meet at
# the upper crossroads, place_7 to place_10 at the lower.
LINES = {
    "place_1": "M431 154V335",
    "place_2": "M189 335H431",
    "place_3": "M670 335H431",
    "place_4": "M431 335V528",
    "places_2_4": "M189 335V430Q200 520 280 531H431",
    "places_3_4": "M670 335V430Q660 520 580 531H431",
    "places_4_7": "M431 528V823",
    "places_5_7": "M146 715Q152 866 292 864Q380 858 431 823",
    "places_6_7": "M714 715Q708 866 568 864Q480 858 431 823",
    "place_7": "M431 823V1087",
    "place_8": "M225 1087H431",
    "place_9": "M633 1087H431",
    "place_10": "M431 1087V1323",
    "places_5_7_beside": "M146 715Q312 684 431 823",
    "places_6_7_beside": "M714 715Q548 684 431 823",
}
WOUND = {"places_2_4", "places_3_4", "places_5_7", "places_6_7"}
PLACES = [(431, 154), (188, 334), (670, 334), (430, 529), (146, 715), (714, 715), (430, 824), (225, 1087), (633, 1088), (430, 1323)]
CROSSROADS = {"upper": (431, 335), "lower": (431, 1087)}
RING, CIRCLE = 62, 19  # radius of a place's ring and of a crossroads' circle

NOTHING = -99.0  # the height where nothing is drawn


def points(path: str) -> np.ndarray:
    """An SVG path of M, H, V and Q as a row of points."""
    row, here = [], np.zeros(2)
    for command, numbers in re.findall(r"([MHVQ])([^MHVQ]*)", path):
        n = [float(x) for x in numbers.split()]
        t = np.linspace(0, 1, 60)[1:, None]
        if command == "M":
            here = np.array(n)
            row = [here[None]]
            continue
        if command == "Q":
            bend, end = np.array(n[:2]), np.array(n[2:])
            row.append((1 - t) ** 2 * here + 2 * t * (1 - t) * bend + t * t * end)
        else:
            end = np.array([n[0], here[1]] if command == "H" else [here[0], n[0]])
            row.append(here + (end - here) * t)
        here = end
    return np.concatenate(row)


def along(path: np.ndarray) -> np.ndarray:
    """How far along the path each point is."""
    return np.r_[0, np.cumsum(np.hypot(*np.diff(path, axis=0).T))]


def evenly(path: np.ndarray, *more: np.ndarray):
    """The path with a point every STEP, how far along each is, its length, and `more` values at them."""
    far = along(path)
    at = np.arange(0, far[-1], STEP)
    return np.c_[np.interp(at, far, path[:, 0]), np.interp(at, far, path[:, 1])], at, far[-1], *(np.interp(at, far, m) for m in more)


def sideways(path: np.ndarray):
    """The direction of the path at each point, and the direction across it."""
    ahead = np.gradient(path, axis=0)
    ahead = ahead / (np.hypot(*ahead.T)[:, None] + 1e-9)
    return ahead, np.c_[-ahead[:, 1], ahead[:, 0]]


def wander(rng, n: int, length: float) -> np.ndarray:
    """n smooth random values between -1 and 1 that change over about `length`."""
    x = gaussian_filter(rng.standard_normal(n + int(length * 8)), length)[int(length * 4):][:n]
    return x / (np.abs(x).max() + 1e-9)


def clouds(rng, sizes, weights) -> np.ndarray:
    """Random patches over the whole page, of several sizes at once."""
    out = np.zeros((H, W), np.float32)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for size, weight in zip(sizes, weights):
        k = max(1, int(size / 3))
        small = gaussian_filter(rng.standard_normal((H // k + 9, W // k + 9)).astype(np.float32), size / k)
        small /= small.std()
        out += weight * map_coordinates(small, [yy / k + 2, xx / k + 2], order=1)
    return out / np.sqrt(np.sum(np.square(weights)))


class Iron:
    """The height of the metal at every pixel."""

    def __init__(self):
        self.height = np.full((H, W), NOTHING, np.float32)

    def ball(self, x, y, z, r):
        x, y, z, r = x * SCALE, y * SCALE, z * SCALE, r * SCALE
        x0, x1 = max(0, int(x - r)), min(W, int(x + r) + 2)
        y0, y1 = max(0, int(y - r)), min(H, int(y + r) + 2)
        if x1 <= x0 or y1 <= y0:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1]
        inside = r * r - (xx - x) ** 2 - (yy - y) ** 2
        top = np.where(inside > 0, z + np.sqrt(np.maximum(inside, 0)), NOTHING)
        np.maximum(self.height[y0:y1, x0:x1], top, out=self.height[y0:y1, x0:x1])

    def thorn(self, rng, x, y, angle, length, r, z=0.0):
        bend = rng.uniform(-0.05, 0.05) * 2.2
        for i in np.arange(0, length, STEP):
            left = 1 - i / length
            self.ball(x, y, z + 0.06 * i, max(0.45, r * left ** 0.7))
            x += np.cos(angle) * STEP
            y += np.sin(angle) * STEP
            angle += bend * STEP * (1.6 - left)

    def vine(self, rng, path, wound=None):
        """One vine along the path. `wound`: (0 or 1, a random source both vines
        of a pair share) for a vine that winds around another."""
        path, at, length = evenly(path)
        n = len(path)
        depth, restless = np.zeros(n), 1.0
        if wound:
            side, shared = wound
            _, across = sideways(path)
            ends = np.minimum(1, np.minimum(at, length - at) / 50)
            sag = wander(shared, n, 80 / STEP) * 8
            turn = np.cumsum(1 + 0.30 * wander(shared, n, 45 / STEP)) * STEP / 80 * 2 * np.pi + 0.6 + side * np.pi
            swing = 13.5 * (1 + 0.22 * wander(shared, n, 38 / STEP))
            path, at, length, depth = evenly(path + across * (ends * (sag + np.sin(turn) * swing))[:, None], np.cos(turn) * 9)
            n, restless = len(path), 0.18
        _, across = sideways(path)
        ends = np.minimum(1, np.minimum(at, length - at) / 60) * restless
        path = path + across * (ends * (wander(rng, n, 62 / STEP) * 12 + wander(rng, n, 17 / STEP) * 4))[:, None]
        _, across = sideways(path)
        thick = (4.3 if wound else 5.4) * (1 + 0.28 * wander(rng, n, 18 / STEP) + 0.16 * wander(rng, n, 4 / STEP))
        for i in range(n):
            self.ball(*path[i], depth[i], thick[i])
        # A thinner shoot creeps around a vine that stands alone.
        turn = np.cumsum(1 + 0.5 * wander(rng, n, 50 / STEP)) * STEP / 52 * 2 * np.pi + rng.uniform(0, 6)
        swing = 8.2 * (1 + 0.4 * wander(rng, n, 40 / STEP)) * np.minimum(1, ends + 0.3)
        shoot = path + across * (np.sin(turn) * swing)[:, None]
        thin = 2.5 * (1 + 0.2 * wander(rng, n, 7 / STEP))
        if not wound:
            for i in range(n):
                self.ball(*shoot[i], np.cos(turn[i]) * 6, thin[i])
        x = rng.uniform(40, 60)
        while x < length - 40:
            i, side = int(x / STEP), rng.choice([-1, 1])
            stem, r = (path, thick[i]) if wound or rng.random() < 0.6 else (shoot, thin[i])
            angle = np.arctan2(*(across[i] * side)[::-1]) + rng.uniform(-0.6, 0.6)
            self.thorn(rng, *(stem[i] + across[i] * side * r * 0.5), angle, rng.uniform(11, 20), rng.uniform(2.3, 3.2), 1 + depth[i])
            x += rng.uniform(17, 40) * (1.5 if wound else 1)

    def ring(self, rng, cx, cy, radius, r=None):
        """A place's ring of two thorny vines; with `r` a plain, thick circle."""
        n = int(2 * np.pi * radius / 0.6)
        u = np.linspace(0, 2 * np.pi, n, endpoint=False)

        def uneven(few, many):
            return sum(rng.normal() * np.sin(j * u + rng.uniform(0, 6)) for j in range(few, many)) / np.sqrt(many - few)

        rough = radius + uneven(2, 6) * radius * 0.012
        if r:
            thick = r * (1 + 0.10 * uneven(6, 30))
            for i in range(n):
                self.ball(cx + np.cos(u[i]) * rough[i], cy + np.sin(u[i]) * rough[i], 0, max(1, thick[i]))
            return
        for k in range(2):
            turn = u * 7 + k * np.pi + uneven(1, 4) * 0.4
            out = rough + np.sin(turn) * 3.6
            thick = (2.3 if k else 3.3) * (1 + 0.12 * uneven(6, 40))
            for i in range(n):
                self.ball(cx + np.cos(u[i]) * out[i], cy + np.sin(u[i]) * out[i], np.cos(turn[i]) * 3.6 * 0.8, thick[i])
        for a in np.sort(rng.uniform(0, 2 * np.pi, 7)):
            self.thorn(rng, cx + np.cos(a) * (radius + 2), cy + np.sin(a) * (radius + 2), a + rng.uniform(-0.7, 0.7), rng.uniform(10, 15), 2.8, 1)


WHOLE = (slice(0, H), slice(0, W))


def around(height: np.ndarray, room: int = 24 * SCALE):
    """The part of the page something is drawn on, with some room around it."""
    drawn = height > -50
    ys, xs = np.flatnonzero(drawn.any(1)), np.flatnonzero(drawn.any(0))
    return (slice(max(0, ys[0] - room) // SCALE * SCALE, min(H, (ys[-1] + room) // SCALE * SCALE)),
            slice(max(0, xs[0] - room) // SCALE * SCALE, min(W, (xs[-1] + room) // SCALE * SCALE)))


def between(x, low, high):
    return np.clip((x - low) / (high - low), 0, 1)


def blend(colour, other, share):
    return colour + (np.array(other) - colour) * share[..., None]


def paint(iron: Iron, patches, awake: bool, part=WHOLE):
    """Light and rust: the colour of each pixel, and where there is metal (0 or 1)."""
    pits, rust, crust, green = (p[part] for p in patches)
    height = iron.height[part]
    solid = height > -50
    h = np.where(solid, height + pits * 0.231 * SCALE, -7 * SCALE)
    gy, gx = np.gradient(gaussian_filter(h, 0.8))
    nz = 1 / np.sqrt(1 + gx * gx + gy * gy)
    nx, ny = -gx * nz, -gy * nz
    light = np.array([-0.5, -0.62, 0.6])
    light /= np.linalg.norm(light)
    lit = np.clip(nx * light[0] + ny * light[1] + nz * light[2], 0, 1)
    half = light + np.array([0, 0, 1])
    half /= np.linalg.norm(half)
    shine = np.clip(nx * half[0] + ny * half[1] + nz * half[2], 0, 1) ** 26
    creases = np.clip(1 + (h - gaussian_filter(h, 4 * SCALE)) / (9 * SCALE), 0.35, 1.15)[..., None]

    colour = np.empty((*height.shape, 3), np.float32)
    colour[:] = (58, 50, 45)  # old iron
    colour = blend(colour, (100, 53, 30), between(rust, -0.9, 0.5))
    colour = blend(colour, (146, 78, 38), between(rust + 0.35 * crust, 0.5, 1.7) * 0.9)
    colour = blend(colour, (190, 138, 88), between(crust, 1.35, 2.3) * 0.55)
    colour = blend(colour, (84, 104, 88), between(green, 1.0, 1.9) * 0.55)
    colour = blend(colour, (26, 18, 15), between(-pits, 1.0, 2.2) * 0.8)
    bare = between(-rust, 0.2, 1.5)
    if awake:
        colour = colour * (0.2 + 1.25 * lit)[..., None] * creases + np.array([235, 205, 170]) * (shine * (0.16 + 0.5 * bare))[..., None]
    else:
        grey = colour.mean(2, keepdims=True)
        colour = grey + (colour - grey) * 0.5
        colour = colour * (0.11 + 0.40 * lit)[..., None] * creases + np.array([120, 112, 104]) * (shine * (0.05 + 0.16 * bare))[..., None]
    return np.clip(colour, 0, 255), solid.astype(np.float32)


def save(name: str, colour, alpha, shadow: float, holes=(), part=WHOLE, crop=True):
    """Write one picture, half the size it was drawn at. `holes`: circles (x, y, r) cut out. Returns its box."""
    top, left = part[0].start, part[1].start
    rows, columns = alpha.shape
    shade = gaussian_filter(alpha, 2.6 * SCALE) * shadow
    shade = np.clip(np.roll(shade, (2 * SCALE, SCALE), (0, 1)) * 1.5, 0, 0.85)
    whole = alpha + (1 - alpha) * shade
    colour = colour * alpha[..., None] / np.maximum(whole, 1e-4)[..., None]
    if holes:
        yy, xx = np.mgrid[top:top + rows, left:left + columns]
        for x, y, r in holes:
            whole = whole * np.clip((np.hypot(xx - x * SCALE, yy - y * SCALE) - r * SCALE) / 1.5 + 0.5, 0, 1)
    pixels = np.dstack([colour * whole[..., None], whole * 255])
    pixels = pixels.reshape(rows // SCALE, SCALE, columns // SCALE, SCALE, 4).mean((1, 3))
    share = pixels[..., 3:] / 255
    pixels[..., :3] = np.where(share > 0, pixels[..., :3] / np.maximum(share, 1e-4), 0)
    picture = Image.fromarray(np.clip(pixels + 0.5, 0, 255).astype(np.uint8), "RGBA")
    box = (0, 0, WIDTH, HEIGHT)
    if crop:
        seen = np.argwhere(pixels[..., 3] > 3)
        (y0, x0), (y1, x1) = seen.min(0), seen.max(0) + 1
        picture = picture.crop((int(x0), int(y0), int(x1), int(y1)))
        box = tuple(int(v) for v in (x0 + left // SCALE, y0 + top // SCALE, x1 + left // SCALE, y1 + top // SCALE))
    picture.save(PICTURES / f"{name}.webp", quality=86, alpha_quality=90, method=6)
    return box


def main() -> None:
    PICTURES.mkdir(parents=True, exist_ok=True)
    BOXES.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(99)
    patches = (clouds(rng, [1.3, 3.2, 8], [.6, 1, .7]), clouds(rng, [4, 14, 45], [.6, 1, .9]),
               clouds(rng, [2, 6, 18], [.8, 1, .5]), clouds(rng, [9, 30], [1, 1]))

    vines, web = {}, Iron()
    for i, (name, path) in enumerate(LINES.items()):
        vines[name] = Iron()
        for side in range(2 if name in WOUND else 1):
            pair = (side, np.random.default_rng(SEED * 500 + i)) if name in WOUND else None
            vines[name].vine(np.random.default_rng(SEED * 1000 + i * 10 + side), points(path), pair)
        np.maximum(web.height, vines[name].height, out=web.height)
    rings = Iron()
    for k, (x, y) in enumerate(PLACES):
        rings.ring(np.random.default_rng(SEED * 77 + k), x, y, RING)

    # Each line awake, without what the rings and circles cover.
    holes = [(x, y, RING - 2) for x, y in PLACES] + [(x, y, CIRCLE - 2) for x, y in CROSSROADS.values()]
    boxes = {}
    for name, vine in vines.items():
        part = around(vine.height)
        colour, alpha = paint(vine, patches, True, part)
        boxes[name] = save(name, colour, np.where(rings.height[part] > -50, 0, alpha), 0.55, holes, part)

    circles = Iron()
    for k, (x, y) in enumerate(CROSSROADS.values()):
        circles.ring(np.random.default_rng(SEED * 55 + k), x, y, CIRCLE, 4.4)
        circles.ring(np.random.default_rng(3 + k), x, y, 3, 3)
    yy, xx = np.mgrid[0:H, 0:W]
    for name, (x, y) in CROSSROADS.items():
        one = Iron()
        one.height = np.where(np.hypot(xx - x * SCALE, yy - y * SCALE) < 34 * SCALE, circles.height, NOTHING).astype(np.float32)
        part = around(one.height)
        boxes[name] = save(name, *paint(one, patches, True, part), 0, part=part)

    # The dark web, on it the rings and circles, a little brighter, over their dark ground.
    colour, alpha = paint(web, patches, False)
    for x, y, r in [(x, y, RING) for x, y in PLACES] + [(x, y, CIRCLE - 1) for x, y in CROSSROADS.values()]:
        ground = np.clip((r * SCALE - np.hypot(xx - x * SCALE, yy - y * SCALE)) / 1.5 + 0.5, 0, 1) * 0.94
        colour = colour * (1 - ground[..., None]) + np.array([11, 9, 8]) * ground[..., None]
        alpha = alpha * (1 - ground) + ground
    np.maximum(rings.height, circles.height, out=rings.height)
    ring_colour, ring_alpha = paint(rings, patches, False)
    colour = np.where(ring_alpha[..., None] > 0, np.clip(ring_colour * 1.55, 0, 255), colour)
    save("web", colour, np.maximum(alpha, ring_alpha), 0.6, crop=False)

    percent = {name: [round(v, 3) for v in (x0 / WIDTH * 100, y0 / HEIGHT * 100, (x1 - x0) / WIDTH * 100, (y1 - y0) / HEIGHT * 100)]
               for name, (x0, y0, x1, y1) in boxes.items()}
    BOXES.write_text(
        "// Written by scripts/draw_soul_lines.py: where each picture in public/images/character/soul lies\n"
        "// on the soul page, in percent of its width and height: left, top, width, height.\n"
        "export const LINE_BOXES = {\n"
        + "".join(f"  {name}: {box},\n" for name, box in percent.items())
        + "} as const;\n")


if __name__ == "__main__":
    main()
