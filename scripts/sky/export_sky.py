"""Writes a generated sky (generate_sky.py) as scripts/sky/sky-generated.json, version 2, to
compare with the star file the game reads, backend/data/sky.json. It never writes that one:
players' star maps point into it (ARCHITECTURE.md "Changing the sky's data").

    python3 scripts/sky/export_sky.py scripts/sky/sky-designs.pkl

The file holds, per region, its five sets of figures at full size (x, y on a disc of
radius 1, y down, 0 at the top), and the life places per birth sign. The other two sizes
follow from "shrink": outer regions keep this share of a star's distance to the rim per
size (0.5: it halves), the centre this share of its distance to the middle.
"""
import json
import math
import pickle
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BEFORE = json.loads((HERE / "sky-before-openings.json").read_text(encoding="utf-8"))
LIVE = ROOT / "backend" / "data" / "sky.json"  # the star file the game reads: never written here
OUT = HERE / "sky-generated.json"
SHRINK = {"outer": 0.5, "centre": 0.7}
CYCLE = 5


def to_xy(lon, lat):
    r, a = (90 - abs(lat)) / 90, math.radians(lon)
    return [round(math.sin(a) * r, 4), round(-math.cos(a) * r, 4)]


def figures_of(S):
    """The set's figures: each its stars in order (each touching an earlier one) and lines."""
    labels = S.get("labels") or []
    out = []
    for f in sorted(set(S["fig"])):
        index = [k for k in range(len(S["stars"])) if S["fig"][k] == f]
        local = {k: i for i, k in enumerate(index)}
        lines = sorted((min(local[u], local[v]), max(local[u], local[v])) for u, v in S["lines"] if u in local and v in local)
        stars = [[round(S["stars"][k][0], 4), round(S["stars"][k][1], 4)] for k in index]
        joined = {frozenset(l) for l in lines}
        for star in range(1, len(stars)):  # what the story star order relies on
            assert any(frozenset((star, earlier)) in joined for earlier in range(star)), (f, star)
        figure = {}
        label = labels[f] if f < len(labels) else None
        if label and label[0] == "sign":
            figure["birthsign"] = label[1]
        elif label and label[0] == "name":
            figure["name"] = label[1]
        figure["stars"] = stars
        figure["lines"] = [list(l) for l in lines]
        out.append(figure)
    return out


def export(designs, out=OUT):
    if Path(out).resolve() == LIVE.resolve():
        sys.exit(f"Not writing {LIVE}: players' star maps point into it. Write the new sky elsewhere and "
                 "compare; replacing the star file is a step of its own (ARCHITECTURE.md \"Changing the sky's data\").")
    regions = []
    for r in BEFORE["regions"]:
        sets = designs[r["group"]]
        assert len(sets) == CYCLE
        regions.append({"group": r["group"], "disc": r["disc"], "from": r["from"], "sets": [figures_of(S) for S in sets]})
    life = {f["birthsign"]: [to_xy(*p) for p in f["lifePlaces"]] for f in BEFORE["figures"] if "birthsign" in f}
    head = {
        "_comment": (
            "The sky of souls with openings (ARCHITECTURE.md 'The sky of souls'), version 2, made by "
            "scripts/sky/generate_sky.py, which never writes it again (it writes scripts/sky/sky-generated.json, "
            "to compare): tune stars here by hand and rerun tests/test_sky.py. Two discs (0, 1); points are [x, y] on a disc of radius 1, y down, the top at "
            "[0, -1]. Regions are the genre groups of story-genres.json: per disc one circle in the centre "
            "('from': null, radius (90 - core) / 90) and three curved ones round it, 120 degrees wide from "
            "longitude 'from' at the circle, turned by 'twist' degrees at the rim. Each region has 5 sets of "
            "figures, drawn here at full size. At its level n (its openings) a region shows set (a - n) mod 5 "
            "at size a: 0 large, 1 middle, 2 grey; each opening the large shrink, the grey leave, a new "
            "large set comes, after 5 openings the sky is the start again. A smaller size: outer regions keep "
            "'shrink.outer' of a star's distance to the rim per size, the centre 'shrink.centre' of its "
            "distance to the middle. A figure's first star is taken first, every other star touches an earlier "
            "one; a birth sign is named by its id (characterOptions.ts). 'lifePlaces': where the life stars "
            "of the heroes born under a sign lie (backend/sky.py stores the number of the place); only add. "
            "Once players have stars, never remove a figure or a star and never change their order: a story "
            "keeps 'region, opening, figure, star' (in the beta a new sky may replace this one if every player's "
            "star map is deleted with it). Moving stars is fine if the tests still pass."
        ),
        "version": 2,
        "core": BEFORE["core"],
        "twist": BEFORE["twist"],
        "cycle": CYCLE,
        "shrink": SHRINK,
    }
    # One figure per line, so a change reads well in a diff.
    lines = ["{"] + [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}," for k, v in head.items()]
    lines.append('  "regions": [')
    for i, r in enumerate(regions):
        lines.append(f'    {{"group": {json.dumps(r["group"])}, "disc": {r["disc"]}, "from": {json.dumps(r["from"])}, "sets": [')
        for s, figures in enumerate(r["sets"]):
            lines.append("      [")
            for k, f in enumerate(figures):
                lines.append("        " + json.dumps(f, separators=(", ", ": ")) + ("," if k < len(figures) - 1 else ""))
            lines.append("      ]" + ("," if s < len(r["sets"]) - 1 else ""))
        lines.append("    ]}" + ("," if i < len(regions) - 1 else ""))
    lines.append("  ],")
    lines.append('  "lifePlaces": {')
    items = list(life.items())
    for i, (sign, places) in enumerate(items):
        lines.append(f"    {json.dumps(sign)}: {json.dumps(places)}" + ("," if i < len(items) - 1 else ""))
    lines.append("  }")
    lines.append("}")
    text = "\n".join(lines) + "\n"
    json.loads(text)  # it must read back
    out.write_text(text, encoding="utf-8")
    print(out, len(text) // 1024, "KiB")


if __name__ == "__main__":
    export(pickle.loads(Path(sys.argv[1]).read_bytes()))
