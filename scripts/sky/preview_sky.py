"""A page to look at the sky with openings: both discs, every region with its own + / -
(regions open on their own), the opening's popup and zoom, the soul stars, names, and red
marks for tappable stars too close or crossing lines. Reads backend/data/sky.json, so it
shows hand-tuned stars too.

    python3 scripts/sky/preview_sky.py            -> scripts/sky/sky-preview.html (open it in a browser)
"""
import json
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SKY = json.loads((ROOT / "backend" / "data" / "sky.json").read_text(encoding="utf-8"))
OPTIONS = (ROOT / "app" / "lib" / "characterOptions.ts").read_text(encoding="utf-8")
SIGN_NAMES = dict(re.findall(r'id:\s*"([a-z_]+)",\s*\n\s*name:\s*"([^"]+)"', OPTIONS))
CORE, TWIST = SKY["core"], SKY["twist"]
C = (90 - CORE) / 90


def on_disc(lon, lat):
    r, a = (90 - abs(lat)) / 90, math.radians(lon)
    return [round(math.sin(a) * r, 4), round(-math.cos(a) * r, 4)]


def sized(inner, p, size):
    x, y = p
    if inner:
        k = SKY["shrink"]["centre"] ** size
    else:
        r = math.hypot(x, y)
        k = (1 - (1 - r) * SKY["shrink"]["outer"] ** size) / r
    return [round(x * k, 4), round(y * k, 4)]


def region_sets(r):
    inner = r["from"] is None
    out = []
    for figures in r["sets"]:
        fig, lines, names, stars = [], [], [], []
        for f, figure in enumerate(figures):
            base = len(stars)
            stars += figure["stars"]
            fig += [f] * len(figure["stars"])
            lines += [[base + a, base + b] for a, b in figure["lines"]]
            if figure.get("birthsign"):
                names.append({"name": SIGN_NAMES.get(figure["birthsign"], figure["birthsign"]), "sign": True})
            else:
                names.append({"name": figure.get("name"), "sign": False})
        out.append({"fig": fig, "names": names, "lines": lines, "pos": [[sized(inner, p, a) for p in stars] for a in range(3)]})
    return out


regions = []
for r in SKY["regions"]:
    border = None
    if r["from"] is not None:
        border = [on_disc(r["from"] + TWIST * (CORE - CORE * (1 - i / 16)) / CORE, CORE * (1 - i / 16)) for i in range(17)]
    regions.append({"name": r["group"], "disc": r["disc"], "inner": r["from"] is None, "border": border})
life = []
for r in SKY["regions"]:
    sign = r["sets"][0][0]["birthsign"]
    for n, p in enumerate(SKY["lifePlaces"][sign], start=1):
        life.append({"disc": r["disc"], "p": p, "region": r["group"], "sign": SIGN_NAMES.get(sign, sign), "n": n})
label = "The sky (backend/data/sky.json)"
data = {
    "C": round(C, 4), "regions": regions, "life": life,
    "variants": {label: {r["group"]: region_sets(r) for r in SKY["regions"]}},
    "cyclic": {label: [r["group"] for r in SKY["regions"]]}, "grow": [label],
}
html = (HERE / "preview.template.html").read_text(encoding="utf-8").replace("/*DATA*/null", json.dumps(data, separators=(",", ":")))
out = HERE / "sky-preview.html"
out.write_text(html, encoding="utf-8")
print(out, len(html) // 1024, "KiB")
