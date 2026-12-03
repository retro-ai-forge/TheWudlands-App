"""The star file (backend/data/sky.json, ARCHITECTURE.md "The sky of souls"):
the rules its figures must keep, whatever is added or moved later."""

import json
import math
from itertools import combinations
from pathlib import Path

import pytest

from backend import story_genres

DATA = Path(__file__).resolve().parent.parent / "backend" / "data"
SKY = json.loads((DATA / "sky.json").read_text(encoding="utf-8"))
REGIONS = {r["group"]: r for r in SKY["regions"]}
BIRTHSIGNS = json.loads((DATA / "character-creation-rules.json").read_text(encoding="utf-8"))["birthsigns"]

# On a disc of radius 1: stars far enough apart to tap on a phone, and off other lines.
STAR_GAP = 0.084
LINE_GAP = 0.055


def place(star):
    lon, lat = star
    r, a = (90 - abs(lat)) / 90, math.radians(lon)
    return math.sin(a) * r, -math.cos(a) * r


def name(figure):
    return figure.get("name") or figure["birthsign"]


def disc(figure):
    return REGIONS[figure["region"]]["disc"]


def region_at(d, star):
    """The region a place lies in."""
    lon, lat = star
    if abs(lat) >= SKY["core"]:
        return next(g for g, r in REGIONS.items() if r["disc"] == d and r["from"] is None)
    turned = lon - SKY["twist"] * (SKY["core"] - abs(lat)) / SKY["core"]
    return next(
        g for g, r in REGIONS.items()
        if r["disc"] == d and r["from"] is not None and (turned - r["from"]) % 360 < 120
    )


def side(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def cross(a, b, c, d):
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def to_line(p, a, b):
    length = math.dist(a, b) ** 2
    t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length))
    return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))


FIGURES = [
    {"name": name(f), "disc": disc(f), "stars": [place(s) for s in f["stars"]], "lines": f["lines"]}
    for f in SKY["figures"]
]
SAME_DISC = [(f, g) for f, g in combinations(FIGURES, 2) if f["disc"] == g["disc"]]


def test_the_regions_are_the_genre_groups():
    assert sorted(REGIONS) == sorted(c["title"] for c in story_genres.CATEGORIES)
    for d in (0, 1):
        starts = [r["from"] for r in SKY["regions"] if r["disc"] == d]
        assert starts.count(None) == 1 and len(starts) == 4
        around = sorted(s for s in starts if s is not None)
        assert [b - a for a, b in zip(around, around[1:])] == [120, 120]


def test_every_region_begins_with_a_birth_sign_and_every_sign_is_there_once():
    first = {}
    for f in SKY["figures"]:
        first.setdefault(f["region"], f)
    assert set(first) == set(REGIONS)
    assert sorted(f["birthsign"] for f in first.values()) == sorted(BIRTHSIGNS)
    named = [name(f) for f in SKY["figures"]]
    assert len(named) == len(set(named))
    assert sum("birthsign" in f for f in SKY["figures"]) == len(BIRTHSIGNS)


@pytest.mark.parametrize("figure", SKY["figures"], ids=name)
def test_a_new_star_always_touches_an_earlier_one(figure):
    joined = {frozenset(line) for line in figure["lines"]}
    assert len(joined) == len(figure["lines"]) and all(len(line) == 2 for line in joined)
    assert {i for line in joined for i in line} == set(range(len(figure["stars"])))
    for star in range(1, len(figure["stars"])):
        assert any(frozenset((star, earlier)) in joined for earlier in range(star)), star


@pytest.mark.parametrize("figure", SKY["figures"], ids=name)
def test_the_stars_lie_on_their_disc_and_at_most_a_little_in_a_neighbour_region(figure):
    sign = -1 if disc(figure) else 1
    assert all(0 <= lon < 360 and 5 < sign * lat < 90 for lon, lat in figure["stars"])
    at_home = [region_at(disc(figure), s) == figure["region"] for s in figure["stars"]]
    assert sum(at_home) >= len(at_home) * 0.7


def test_no_line_crosses_another():
    for f, g in [*SAME_DISC, *((f, f) for f in FIGURES)]:
        for a, b in f["lines"]:
            for c, d in g["lines"]:
                crossing = cross(f["stars"][a], f["stars"][b], g["stars"][c], g["stars"][d])
                assert not crossing, (f["name"], g["name"])


def test_stars_keep_their_distance_from_stars_and_lines():
    for d in (0, 1):
        stars = [(f["name"], i, s) for f in FIGURES if f["disc"] == d for i, s in enumerate(f["stars"])]
        for (n1, i, p), (n2, j, q) in combinations(stars, 2):
            assert math.dist(p, q) >= STAR_GAP, (n1, i, n2, j)
        for f in FIGURES:
            if f["disc"] != d:
                continue
            for a, b in f["lines"]:
                for n, i, p in stars:
                    if n != f["name"] or i not in (a, b):
                        assert to_line(p, f["stars"][a], f["stars"][b]) >= LINE_GAP, (n, i, f["name"])


def test_life_places_lie_near_their_sign_clear_of_everything():
    for d in (0, 1):
        signs = [f for f in SKY["figures"] if "birthsign" in f and disc(f) == d]
        assert all("lifePlaces" not in f for f in SKY["figures"] if "birthsign" not in f)
        places = [(f["birthsign"], i, place(p)) for f in signs for i, p in enumerate(f["lifePlaces"])]
        for (n1, i, p), (n2, j, q) in combinations(places, 2):
            assert math.dist(p, q) >= 0.12, (n1, i, n2, j)
        for n, i, p in places:
            own = next(f for f in FIGURES if f["name"] == n)
            assert min(math.dist(p, s) for s in own["stars"]) <= 0.25 and math.hypot(*p) <= 0.93, (n, i)
            for f in (f for f in FIGURES if f["disc"] == d):
                assert min(math.dist(p, s) for s in f["stars"]) >= 0.09, (n, i, f["name"])
                assert min(to_line(p, f["stars"][a], f["stars"][b]) for a, b in f["lines"]) >= 0.07, (n, i, f["name"])


# A hero's life star hangs from one star of their sign by a thin line, which never
# changes: "lifeLinks" names that star for each life place, fixed once. New places
# may add a line; the ones below may never be changed.
FIXED_LIFE_LINKS = {
    "far_sight_rune": [4, 2, 4, 1, 4, 3, 3, 1, 1, 4],
    "hearthfinder_sigil": [0, 0, 2, 2, 1, 1, 5, 2, 5, 1],
    "legend_crest": [0, 0, 1, 2, 3, 4, 4, 6, 3, 4],
    "fortunes_thistle": [0, 0, 0, 1, 3, 2, 3, 5, 5, 0],
    "courtseers_eye": [0, 1, 1, 5, 5, 4, 3, 2, 4, 6],
    "grit_stitch_brand": [0, 0, 4, 3, 4, 3, 2, 6, 4, 1],
    "fatecoil_mark": [0, 1, 0, 1, 3, 2, 6, 5, 5, 6],
    "glassvein_birthmark": [0, 1, 0, 1, 3, 2, 7, 6, 2, 7],
}
LIFE_LINE_LONGEST = 0.25
# How close a life line may pass a star or another life star: about 4 drawing units
# clear of its rays (SkyMap.tsx draws a disc 179 units wide).
LIFE_LINE_STAR_GAP = 0.05
LIFE_LINE_PLACE_GAP = 0.055


def life_lines(d):
    lines = []
    for f in SKY["figures"]:
        if "birthsign" in f and disc(f) == d:
            own = next(g for g in FIGURES if g["name"] == f["birthsign"])
            for i, (p, k) in enumerate(zip(f["lifePlaces"], f["lifeLinks"])):
                lines.append((f["birthsign"], i, k, place(p), own["stars"][k]))
    return lines


def test_every_life_place_has_its_line_and_none_ever_changes():
    for f in SKY["figures"]:
        if "birthsign" not in f:
            assert "lifeLinks" not in f, name(f)
            continue
        links = f["lifeLinks"]
        assert len(links) == len(f["lifePlaces"]), f["birthsign"]
        assert all(0 <= k < len(f["stars"]) for k in links), f["birthsign"]
        fixed = FIXED_LIFE_LINKS[f["birthsign"]]
        assert links[: len(fixed)] == fixed, f"{f['birthsign']}: a hero's line may never change"


def test_life_lines_cross_nothing_and_pass_clear_of_every_star():
    for d in (0, 1):
        lines = life_lines(d)
        same = [f for f in FIGURES if f["disc"] == d]
        for n, i, k, a, b in lines:
            assert math.dist(a, b) <= LIFE_LINE_LONGEST, (n, i)
            for f in same:
                for x, y in f["lines"]:
                    assert not cross(a, b, f["stars"][x], f["stars"][y]), (n, i, f["name"])
                for j, star in enumerate(f["stars"]):
                    if not (f["name"] == n and j == k):
                        assert to_line(star, a, b) >= LIFE_LINE_STAR_GAP, (n, i, f["name"], j)
            for m, j, _, c, e in lines:
                if (m, j) != (n, i):
                    assert not cross(a, b, c, e), (n, i, m, j)
                    assert to_line(c, a, b) >= LIFE_LINE_PLACE_GAP, (n, i, m, j)


def test_the_centre_figures_begin_near_the_centre_but_not_on_it():
    for group, region in REGIONS.items():
        if region["from"] is None:
            first = next(f for f in SKY["figures"] if f["region"] == group)
            assert 0.01 < math.hypot(*place(first["stars"][0])) < 0.12
