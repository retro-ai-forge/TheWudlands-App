"""The star file (backend/data/sky.json, version 2; ARCHITECTURE.md "The sky of souls"):
the rules its figures must keep at every size and every level, whatever is moved later
(scripts/sky/generate_sky.py made it and never writes it again; a hand-tuned star must still pass)."""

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
CYCLE = SKY["cycle"]
CORE = (90 - SKY["core"]) / 90

# On a disc of radius 1: tappable stars (large, middle) far enough apart to tap on a
# phone; a grey one only not on top of another (grey collisions don't matter); a line
# clear of the stars it doesn't join.
TAP_GAP = 0.062
GREY_GAP = 0.02
LINE_GAP = 0.04
GREY_LINE_GAP = 0.012


def sized(region, point, size):
    """A star at a smaller size: outer regions keep 'shrink.outer' of its distance to the
    rim per size, the centre 'shrink.centre' of its distance to the middle."""
    x, y = point
    if REGIONS[region]["from"] is None:
        k = SKY["shrink"]["centre"] ** size
        return x * k, y * k
    r = math.hypot(x, y)
    k = (1 - (1 - r) * SKY["shrink"]["outer"] ** size) / r
    return x * k, y * k


def shown(region, level):
    """What a region shows at a level: (set, size) for the large, middle and grey one."""
    return [((size - level) % CYCLE, size) for size in range(3)]


def copies(region, s, size):
    """A set at a size: its stars and lines as points."""
    stars, lines = [], []
    for figure in REGIONS[region]["sets"][s]:
        pts = [sized(region, p, size) for p in figure["stars"]]
        stars += [(p, size) for p in pts]
        lines += [(pts[a], pts[b], size) for a, b in figure["lines"]]
    return stars, lines


def side(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def cross(a, b, c, d):
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def to_line(p, a, b):
    length = math.dist(a, b) ** 2
    t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / length))
    return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))


def star_gap(size_a, size_b):
    return GREY_GAP if 2 in (size_a, size_b) else TAP_GAP


def check(stars, lines, where):
    for (p, a), (q, b) in combinations(stars, 2):
        assert math.dist(p, q) >= star_gap(a, b) - 1e-9, (where, p, q)
    for (a1, b1, s1), (a2, b2, s2) in combinations(lines, 2):
        if {a1, b1} & {a2, b2}:
            continue
        assert not cross(a1, b1, a2, b2), (where, a1, b1, a2, b2)
    for a, b, size in lines:
        for p, s in stars:
            if p not in (a, b):
                assert to_line(p, a, b) >= (GREY_LINE_GAP if 2 in (size, s) else LINE_GAP) - 1e-9, (where, p, a, b)


def test_the_regions_are_the_genre_groups_with_five_sets_each():
    assert SKY["version"] == 2 and CYCLE == 5
    assert sorted(REGIONS) == sorted(c["title"] for c in story_genres.CATEGORIES)
    for d in (0, 1):
        starts = [r["from"] for r in SKY["regions"] if r["disc"] == d]
        assert starts.count(None) == 1 and len(starts) == 4
        around = sorted(s for s in starts if s is not None)
        assert [b - a for a, b in zip(around, around[1:])] == [120, 120]
    assert all(len(r["sets"]) == CYCLE and all(r["sets"][s] for s in range(CYCLE)) for r in SKY["regions"])


def test_every_region_starts_with_its_birth_sign_and_every_sign_is_there_once():
    first = [r["sets"][0][0] for r in SKY["regions"]]
    assert sorted(f["birthsign"] for f in first) == sorted(BIRTHSIGNS)
    signs = [f["birthsign"] for r in SKY["regions"] for s in r["sets"] for f in s if "birthsign" in f]
    assert sorted(signs) == sorted(BIRTHSIGNS)
    named = [f["name"] for r in SKY["regions"] for s in r["sets"] for f in s if "name" in f]
    assert len(named) == len(set(named))


@pytest.mark.parametrize("region", sorted(REGIONS))
def test_a_new_star_always_touches_an_earlier_one(region):
    for s, figures in enumerate(REGIONS[region]["sets"]):
        for f, figure in enumerate(figures):
            joined = {frozenset(line) for line in figure["lines"]}
            assert len(figure["stars"]) >= 3, (s, f)
            assert len(joined) == len(figure["lines"]) and all(len(line) == 2 for line in joined)
            assert {i for line in joined for i in line} == set(range(len(figure["stars"]))), (s, f)
            for star in range(1, len(figure["stars"])):
                assert any(frozenset((star, earlier)) in joined for earlier in range(star)), (s, f, star)


@pytest.mark.parametrize("region", sorted(REGIONS))
def test_a_region_keeps_the_rules_at_each_of_its_levels(region):
    for level in range(CYCLE):
        stars, lines = [], []
        for s, size in shown(region, level):
            st, ln = copies(region, s, size)
            stars += st
            lines += ln
        check(stars, lines, (region, level))
        assert all(math.hypot(*p) < 1 for p, _ in stars)


@pytest.mark.parametrize("pair", [(a, b) for a, b in combinations(sorted(REGIONS), 2) if REGIONS[a]["disc"] == REGIONS[b]["disc"]],
                         ids=lambda p: " / ".join(p))
def test_two_regions_keep_the_rules_whatever_their_levels(pair):
    """Each region opens on its own: every set at every size of one against every one of the other."""
    a, b = pair
    every = {r: [copies(r, s, size) for s in range(CYCLE) for size in range(3)] for r in pair}
    for sa, la in every[a]:
        for sb, lb in every[b]:
            for (p, x) in sa:
                for (q, y) in sb:
                    assert math.dist(p, q) >= star_gap(x, y) - 1e-9, (a, b, p, q)
            for p1, p2, x in la:
                for q1, q2, y in lb:
                    assert not cross(p1, p2, q1, q2), (a, b)
                for q, y in sb:
                    assert to_line(q, p1, p2) >= (GREY_LINE_GAP if 2 in (x, y) else LINE_GAP) - 1e-9, (a, b, q)
            for q1, q2, y in lb:
                for p, x in sa:
                    assert to_line(p, q1, q2) >= (GREY_LINE_GAP if 2 in (x, y) else LINE_GAP) - 1e-9, (a, b, p)


def test_after_five_openings_the_sky_is_the_start_again():
    for region in REGIONS:
        assert shown(region, CYCLE) == shown(region, 0)


def test_the_centres_large_figures_lie_in_their_outer_ring():
    for region, r in REGIONS.items():
        if r["from"] is None:
            for s in r["sets"]:
                for figure in s:
                    assert all(0.2 <= math.hypot(*p) <= CORE + 0.06 for p in figure["stars"]), region


def test_life_places_lie_on_their_disc_apart_from_each_other():
    """The soul stars are an add-on: figures may pass over them (a tap goes to the real star)."""
    assert sorted(SKY["lifePlaces"]) == sorted(BIRTHSIGNS)
    for d in (0, 1):
        signs = {f["birthsign"] for r in SKY["regions"] if r["disc"] == d for f in r["sets"][0] if "birthsign" in f}
        places = [(sign, i, p) for sign in signs for i, p in enumerate(SKY["lifePlaces"][sign])]
        for (n1, i, p), (n2, j, q) in combinations(places, 2):
            assert math.dist(p, q) >= 0.12, (n1, i, n2, j)
        assert all(math.hypot(*p) <= 0.93 for _, _, p in places)
        assert all(len(SKY["lifePlaces"][sign]) == 10 for sign in signs)
