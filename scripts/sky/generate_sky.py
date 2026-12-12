"""The sky with openings (ARCHITECTURE.md "The sky of souls"): generates every region's five sets
and writes them to OUTDIR/sky-generated.json (export_sky.py), to compare with the star file
backend/data/sky.json, which it never writes. Seeded: the same run gives the same sky.

    python3 scripts/sky/generate_sky.py [OUTDIR]   (OUTDIR: where sky-designs.pkl and sky-generated.json go, default scripts/sky)

Model 13: seeds spread evenly, then every set grows a star at a time in
turns, each star placed with its line at the best place by one of its figures (checked at
all three sizes), so nothing is dropped and figures grow into each other.

Model 12: a new spawn. The geometry is model 11's (gen16.py): growing
doubles a star's distance from the rim (the centre: x 1/0.7 from its middle), level n
shows set (n + age) mod 5, played backwards in the game; today's figures pulled toward
the circle, the birth signs by the circle line, the centre's birth sign in its ring.

1. Stars first, evenly: every set, today's too, takes turns placing one star at the best
   of many candidate places (best-candidate sampling): the one that keeps clearest of every
   star it will share the sky with, at each of its three sizes (large, middle, grey) - the
   levels the set shows at. A set stops when no place is left. So no set is made last.
   The soul stars (the heroes' life places) are blended in: fixed stars at every level,
   which the figures keep a little room from and which count as filled sky.
2. Then the lines: the shortest first over all sets of the disc (Kruskal), never crossing
   a line and never passing too close to a star at any level; chains first, then forks;
   figures of 3 to 8 stars. Stars left alone are dropped.

python3 gen17.py OUTDIR
"""
import math, os, pickle, random, sys
from collections import defaultdict
from pathlib import Path

os.environ['IGNORE_LIFE'] = '1'  # the soul stars are a fun add-on: no rules for them
os.environ.setdefault('F_OUT', '0.5')
os.environ.setdefault('PULL', '0.6')
HERE = Path(__file__).parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE
sys.path.insert(0, str(HERE))
sys.argv = ['sky_model.py', '.', '1.0', 'straight']
import importlib.util
_spec = importlib.util.spec_from_file_location('sky_model', str(HERE / 'sky_model.py'))
g = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g)
g.STAR[2], g.LINE[2] = 0.025, 0.015  # grey: collisions don't matter
g.GAP0['life'], g.GAP0['life_line'] = 0.06, 0.045

CYCLE = 5
R = [float(x) for x in os.environ.get('SPACING', '0.13,0.07,0.045').split(',')]  # room a star wants: large, middle, grey
NB = [0.1, 0.075, 0.055]  # ... from another region's stars
LINE_GAP = [0.055, 0.042, 0.015]  # a line from any other star (grey: collisions don't matter)
NB_LINE = [0.07, 0.055, 0.02]  # ... from another region's stars
R_LIFE = 0.05  # the room a soul star (a life place) wants
LIFE_LINE_GAP = [0.045, 0.035, 0.0]  # a line from a soul star (grey: never mind)
EMAX, EMAX_ATTACH = 0.28, 0.34
COUNT_OUTER, COUNT_CENTRE = (18, 19), (11, 12)  # stars per new set (the centre's ring is about a third as large)
HARD = [0.07, 0.07, 0.025]  # never closer: two tappable stars (large, middle) / with a grey one (only not on top)
HARD_NB = [0.1, 0.075, 0.03]  # ... from another region's stars (by the smaller of the two)
HARD_SOUL = 0.045  # ... from a soul star
AGED_MARGIN = 0.18  # a shrunk copy may lie this far over its region's painted lines (stars move straight out, the regions turn)


def aged_fits(rg, q):
    return g.over_by(rg, q) <= AGED_MARGIN
FIG_MIN, FIG_MAX = 3, 8
CANDIDATES = 80


def level_of(j, a):
    return (j - a) % CYCLE  # growing: set j at age a shows at level j - a


class Grid:
    """Points (or segments, by their boxes) in cells, for nearby lookups."""
    def __init__(self, cell=0.08):
        self.cell = cell
        self.cells = defaultdict(list)

    def _keys(self, x0, y0, x1, y1):
        c = self.cell
        for cx in range(math.floor(x0 / c), math.floor(x1 / c) + 1):
            for cy in range(math.floor(y0 / c), math.floor(y1 / c) + 1):
                yield (cx, cy)

    def add_point(self, p, item):
        self.cells[(math.floor(p[0] / self.cell), math.floor(p[1] / self.cell))].append((p, item))

    def add_seg(self, a, b, item):
        for k in self._keys(min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])):
            self.cells[k].append(((a, b), item))

    def near(self, x0, y0, x1, y1):
        seen = set()
        for k in self._keys(x0, y0, x1, y1):
            for entry in self.cells.get(k, ()):
                if id(entry) not in seen:
                    seen.add(id(entry))
                    yield entry


def spawn_point(rg, rnd):
    """A place for a large star: the region made a bit larger than its painted lines;
    the centre: its outer ring (the inner part holds the shrunk ones)."""
    if g.inner(rg):
        lo, hi = g.LETTER_BAND
        return g.polar(rnd.uniform(0, 2 * math.pi), math.sqrt(rnd.uniform(lo * lo, hi * hi)))
    while True:
        p = g.xy_of(rg, rnd.uniform(-0.15, 1.15), rnd.uniform(-0.1, 1.0))
        if g.fits_region(rg, p):
            return p


def empty_set(j):
    return {'kind': 'slot', 'j': j, 'stars': [], 'lines': [], 'fig': [], 'ages': [[], [], []], 'fixed': 0}


def build_disc(disc):
    global HARD, HARD_NB
    rnd = random.Random(1700 + disc)
    regions = [rg for rg in g.REG if g.REG[rg]['disc'] == disc]
    centre = next(rg for rg in regions if g.inner(rg))
    outers = [rg for rg in regions if rg != centre]
    log = []

    def say(line):
        log.append(line)
        print(line, flush=True)

    # set 0: the centre's birth sign; today's outer figures (pulled, birth sign by the circle), nudged once
    made = {rg: {} for rg in regions}
    today = {rg: [g.set0(rg)] for rg in outers}
    S = g.birth_sign_start(centre, today)
    S['labels'] = [('sign', next(f['birthsign'] for f in g.SKY['figures'] if f['region'] == centre and f.get('birthsign')))]
    S['fixed'] = len(S['stars'])
    made[centre][0] = S
    for rg in outers:
        S0 = g.relax_set0(rg, {o: made[o][0] for o in regions if 0 in made[o]})
        figs = [f for f in g.SKY['figures'] if f['region'] == rg]
        made[rg][0] = {'kind': 'slot', 'j': 0, 'stars': list(S0['stars']), 'lines': list(S0['lines']), 'fig': list(S0['fig']),
                       'ages': [[g.aged(rg, 0, a, q) for q in S0['stars']] for a in range(3)], 'fixed': len(S0['stars']),
                       'labels': [(('sign', f['birthsign']) if f.get('birthsign') else ('name', f['name'])) for f in figs]}
        say(f"{rg}: today's figures nudged, {len(S0['moved'])} stars moved, left {S0['left']:.4f}")
    for rg in regions:
        for j in range(1, CYCLE):
            made[rg][j] = empty_set(j)

    # 1. stars, evenly: every set in turn places one at the best of many candidate places
    stars = [Grid() for _ in range(CYCLE)]
    for rg in regions:
        for j, S in made[rg].items():
            for k in range(len(S['stars'])):
                for a in range(3):
                    stars[level_of(j, a)].add_point(S['ages'][a][k], (rg, j, a, k))
    souls = [g.to_xy(*lp) for f in g.SKY['figures'] if g.REG[f['region']]['disc'] == disc for lp in f.get('lifePlaces', [])]
    # each region opens on its own: between regions, every star and line at every size counts
    every_star, every_seg = Grid(), Grid()
    for rg in regions:
        for j, S in made[rg].items():
            for k in range(len(S['stars'])):
                for a in range(3):
                    every_star.add_point(S['ages'][a][k], (rg, j, a, k))
            for u, v in S['lines']:
                for a in range(3):
                    every_seg.add_seg(S['ages'][a][u], S['ages'][a][v], (rg, j))
    # the soul stars (life places) are a fun add-on: shown, but figures may pass over them

    def score(rg, j, q):
        s = 9.0
        for a in range(3):
            qa = q if a == 0 else g.aged(rg, j, a, q)
            if a and not aged_fits(rg, qa):
                return -1.0
            for p, (org, oj, oa, _) in stars[level_of(j, a)].near(qa[0] - 0.16, qa[1] - 0.16, qa[0] + 0.16, qa[1] + 0.16):
                if org == 'soul':
                    need = (R[a] + R_LIFE) / 2
                else:
                    need = (R[a] + R[oa]) / 2 if org == rg else max((R[a] + R[oa]) / 2, (NB[a] + NB[oa]) / 2)
                d = math.hypot(qa[0] - p[0], qa[1] - p[1]) / need
                if d < s:
                    s = d
        return s

    def hard_ok(rg, j, q, skip=None):
        """The rules' minimum distances at all three sizes: within the region at the level the
        size shows at, toward other regions at every size (they open on their own)."""
        for a in range(3):
            qa = q if a == 0 else g.aged(rg, j, a, q)
            if a and not aged_fits(rg, qa):
                return False
            box = (qa[0] - 0.11, qa[1] - 0.11, qa[0] + 0.11, qa[1] + 0.11)
            for p, (org, oj, oa, ok) in stars[level_of(j, a)].near(*box):
                if org == rg:
                    need = HARD[2] if 2 in (a, oa) else HARD[0]
                    if math.hypot(qa[0] - p[0], qa[1] - p[1]) < need:
                        return False
            for p, (org, oj, oa, ok) in every_star.near(*box):
                if org != rg and math.hypot(qa[0] - p[0], qa[1] - p[1]) < HARD_NB[max(a, oa)]:
                    return False
        return True

    segs = [Grid() for _ in range(CYCLE)]
    for rg in regions:
        for j, S in made[rg].items():
            for u, v in S['lines']:
                for a in range(3):
                    segs[level_of(j, a)].add_seg(S['ages'][a][u], S['ages'][a][v], (rg, j))

    def line_ok(rg, j, x, q):
        """A line from star x of set j to the new place q: never crossing a line, never too close
        to a star - within the region at its level, toward other regions at every size."""
        S = made[rg][j]
        for a in range(3):
            A, B = S['ages'][a][x], (q if a == 0 else g.aged(rg, j, a, q))
            L = level_of(j, a)
            box = (min(A[0], B[0]) - 0.08, min(A[1], B[1]) - 0.08, max(A[0], B[0]) + 0.08, max(A[1], B[1]) + 0.08)
            for (c, d), item in segs[L].near(*box):
                if item[0] == rg and g.crosses(A, B, c, d):
                    return False
            for (c, d), item in every_seg.near(*box):
                if item[0] != rg and g.crosses(A, B, c, d):
                    return False
            for p, (org, oj, oa, ok) in stars[L].near(*box):
                if org == rg and not (oj == j and ok == x) and g.seg_dist(p, A, B) < LINE_GAP[a]:
                    return False
            for p, (org, oj, oa, ok) in every_star.near(*box):
                if org != rg and g.seg_dist(p, A, B) < NB_LINE[max(a, oa)]:
                    return False
            # the new star itself keeps clear of the lines already there
            Bbox = (B[0] - 0.08, B[1] - 0.08, B[0] + 0.08, B[1] + 0.08)
            for (c, d), item in segs[L].near(*Bbox):
                if item[0] == rg and g.seg_dist(B, c, d) < LINE_GAP[a]:
                    return False
            for (c, d), item in every_seg.near(*Bbox):
                if item[0] != rg and g.seg_dist(B, c, d) < NB_LINE[a]:
                    return False
        return True

    def place(rg, j, q, fig, parent=None):
        S = made[rg][j]
        k = len(S['stars'])
        S['stars'].append(q)
        S['fig'].append(fig)
        for a in range(3):
            qa = q if a == 0 else g.aged(rg, j, a, q)
            S['ages'][a].append(qa)
            stars[level_of(j, a)].add_point(qa, (rg, j, a, k))
            every_star.add_point(qa, (rg, j, a, k))
        if parent is not None:
            S['lines'].append((parent, k))
            for a in range(3):
                item = (rg, j, 'trial') if fig == -99 else (rg, j)
                segs[level_of(j, a)].add_seg(S['ages'][a][parent], S['ages'][a][k], item)
                every_seg.add_seg(S['ages'][a][parent], S['ages'][a][k], item)
        return k

    want = {(rg, j): rnd.randint(*(COUNT_CENTRE if g.inner(rg) else COUNT_OUTER)) for rg in regions for j in range(1, CYCLE)}
    seeds = {(rg, j): (rnd.choice((2, 3)) if g.inner(rg) else 3) for rg in regions for j in range(1, CYCLE)}
    turns = [(rg, j) for j in range(1, CYCLE) for rg in regions]
    # the centre's start set: its birth sign and new figures beside it (nothing grows onto the sign)
    want[(centre, 0)] = made[centre][0]['fixed'] + rnd.randint(6, 7)
    seeds[(centre, 0)] = rnd.choice((1, 2))
    turns.insert(0, (centre, 0))
    deg = defaultdict(int)
    # seeds: each set's figures start spread out, all sets in turn
    for r_ in range(3):
        for rg, j in turns:
            if r_ >= seeds[(rg, j)]:
                continue
            cands = [q for q in (spawn_point(rg, rnd) for _ in range(CANDIDATES * 2)) if hard_ok(rg, j, q)]
            # also away from line passing too close: a seed is a star like any other
            cands = [q for q in cands if all(g.seg_dist(q if a == 0 else g.aged(rg, j, a, q), c, d) >= LINE_GAP[a]
                                             for a in range(3) for (c, d), _ in segs[level_of(j, a)].near(
                                                 *(lambda z: (z[0] - 0.08, z[1] - 0.08, z[0] + 0.08, z[1] + 0.08))(q if a == 0 else g.aged(rg, j, a, q))))]
            best = max(((score(rg, j, q), q) for q in cands), key=lambda x: x[0], default=(-1, None))
            if best[1] is not None:
                S = made[rg][j]
                place(rg, j, best[1], (max(S['fig'][:S['fixed']]) + 1 if S['fixed'] else 0) + r_)
    def seed_clear(rg, j, q):
        """A star with no line yet still keeps clear of the lines there (other regions: any size)."""
        for a in range(3):
            qa = q if a == 0 else g.aged(rg, j, a, q)
            box = (qa[0] - 0.08, qa[1] - 0.08, qa[0] + 0.08, qa[1] + 0.08)
            for (c, d), item in segs[level_of(j, a)].near(*box):
                if item[0] == rg and g.seg_dist(qa, c, d) < LINE_GAP[a]:
                    return False
            for (c, d), item in every_seg.near(*box):
                if item[0] != rg and g.seg_dist(qa, c, d) < NB_LINE[a]:
                    return False
        return True

    # growth: all sets in turn, one star each, next to one of their own figures
    fails, done, extra_seeds = defaultdict(int), set(), defaultdict(int)
    while len(done) < len(turns):
        for rg, j in turns:
            if (rg, j) in done:
                continue
            S = made[rg][j]
            if len(S['stars']) >= want[(rg, j)]:
                done.add((rg, j))
                continue
            sizes = defaultdict(int)
            for f in S['fig']:
                sizes[f] += 1
            parents = [k for k in range(S['fixed'], len(S['stars'])) if sizes[S['fig'][k]] < FIG_MAX and deg[(rg, j, k)] < 3]
            ends = [k for k in parents if deg[(rg, j, k)] <= 1]
            options = []
            for _ in range(CANDIDATES * 2):
                pool = ends if ends and rnd.random() < 0.75 else parents  # mostly chains, now and then a fork
                if not pool:
                    break
                x = rnd.choice(pool)
                ang, d = rnd.uniform(0, 2 * math.pi), rnd.uniform(0.1, EMAX)
                q = (S['stars'][x][0] + d * math.cos(ang), S['stars'][x][1] + d * math.sin(ang))
                if not g.fits_region(rg, q) or (g.inner(rg) and not (g.LETTER_BAND[0] <= math.hypot(*q) <= g.LETTER_BAND[1])):
                    continue
                if hard_ok(rg, j, q) and line_ok(rg, j, x, q):
                    options.append((score(rg, j, q), q, x))
            if options:
                s, q, x = max(options, key=lambda o: o[0])
                place(rg, j, q, S['fig'][x], x)
                deg[(rg, j, x)] += 1
                deg[(rg, j, len(S['stars']) - 1)] += 1
                fails[(rg, j)] = 0
            else:
                fails[(rg, j)] += 1
                if fails[(rg, j)] >= 4 and len(set(S['fig'])) < 5 and extra_seeds[(rg, j)] < 3:
                    # stuck: start a new figure where it is best, instead of stopping
                    cands = [q for q in (spawn_point(rg, rnd) for _ in range(CANDIDATES * 2)) if hard_ok(rg, j, q) and seed_clear(rg, j, q)]
                    best = max(((score(rg, j, q), q) for q in cands), key=lambda x: x[0], default=(-1, None))
                    extra_seeds[(rg, j)] += 1
                    if best[1] is not None:
                        place(rg, j, best[1], max(S['fig']) + 1 if S['fig'] else 0)
                        fails[(rg, j)] = 0
                        continue
                if fails[(rg, j)] >= 8:
                    done.add((rg, j))
    say(f"disc {disc}: stars per set " + ', '.join(f"{rg.split(',')[0].split(' ')[0]} {[len(made[rg][j]['stars']) - made[rg][j]['fixed'] for j in range(CYCLE)]}" for rg in regions))
    near_soul = min((math.hypot(S['ages'][a][k][0] - s[0], S['ages'][a][k][1] - s[1]) for rg in regions for j, S in made[rg].items()
                     for k in range(S['fixed'], len(S['stars'])) for a in range(3) for s in souls), default=9)
    say(f"disc {disc}: {len(souls)} soul stars blended in; nearest new star to one {near_soul:.3f}")

    # the last gaps: in each of the five pictures, where a spot is far from every star, a small
    # figure of 3-4 stars for the set that is large there (checked at all three sizes like any other)
    def region_of(q):
        r = math.hypot(*q)
        if r < g.C:
            return centre
        for o in outers:
            u, s = g.us_of(o, q)
            if 0 <= u <= 1 and 0 <= s <= 1:
                return o
        return None

    def biggest_gap(L, tried):
        pts = [p for p, item in ((p, it) for cell in stars[L].cells.values() for p, it in cell) if item[0] != 'soul']
        grid = Grid(0.1)
        for p in pts:
            grid.add_point(p, 0)
        best = (0, None)
        for xi in range(-47, 48):
            for yi in range(-47, 48):
                q = (xi * 0.02, yi * 0.02)
                if math.hypot(*q) > 0.93 or any(math.hypot(q[0] - t_[0], q[1] - t_[1]) < 0.12 for t_ in tried):
                    continue
                d = min((math.hypot(q[0] - p[0], q[1] - p[1]) for p, _ in grid.near(q[0] - 0.3, q[1] - 0.3, q[0] + 0.3, q[1] + 0.3)), default=0.3)
                if d > best[0]:
                    best = (d, q)
        return best

    def unshrink(rg, q, steps):
        """Where a star must be when large for its copy shrunk `steps` times to be at q."""
        if steps == 0:
            return q
        r = math.hypot(*q)
        if g.inner(rg):
            k = 1 / (g.K_IN ** steps)
        else:
            r0 = 1 - (1 - r) * (2 ** steps)
            k = r0 / r if r > 1e-9 else 1
        return (q[0] * k, q[1] * k)

    def in_spawn(rg, q):
        return g.fits_region(rg, q) and (not g.inner(rg) or g.LETTER_BAND[0] <= math.hypot(*q) <= g.LETTER_BAND[1])

    def unplace(rg, j, k0):
        """Take back the stars of set j from index k0 on, with their lines (a trial)."""
        S = made[rg][j]
        gone = set(range(k0, len(S['stars'])))
        for a in range(3):
            L = level_of(j, a)
            for cell in stars[L].cells.values():
                cell[:] = [e for e in cell if not (e[1][0] == rg and e[1][1] == j and e[1][3] in gone)]
            for cell in segs[L].cells.values():
                cell[:] = [e for e in cell if e[1] != (rg, j, 'trial')]
        for cell in every_star.cells.values():
            cell[:] = [e for e in cell if not (e[1][0] == rg and e[1][1] == j and e[1][3] in gone)]
        for cell in every_seg.cells.values():
            cell[:] = [e for e in cell if e[1] != (rg, j, 'trial')]
        del S['stars'][k0:], S['fig'][k0:]
        for a in range(3):
            del S['ages'][a][k0:]
        S['lines'] = [(u, v) for u, v in S['lines'] if u < k0 and v < k0]

    def try_fill(rg, j, steps, qg, d, grow=(2, 3)):
        """A figure of 3-4 stars (1 + one of `grow`) for set j whose copy at size `steps` lies in
        the gap at qg: tried out first (placed, checked, taken back), kept when it reaches 3 stars."""
        S = made[rg][j]
        q0 = unshrink(rg, qg, steps)
        near = lambda q: math.hypot(*(lambda a: (a[0] - qg[0], a[1] - qg[1]))(q if steps == 0 else g.aged(rg, j, steps, q)))
        cands = []
        for _ in range(700):
            ang, rr = rnd.uniform(0, 2 * math.pi), 0.16 * math.sqrt(rnd.random())
            q = (q0[0] + rr * math.cos(ang), q0[1] + rr * math.sin(ang))
            if in_spawn(rg, q) and near(q) < d * 0.85 and hard_ok(rg, j, q) and seed_clear(rg, j, q):
                cands.append((score(rg, j, q) - 3 * near(q), q))
        cands.sort(key=lambda c: -c[0])
        for _, seed_q in cands[:8]:
            k0 = len(S['stars'])
            place(rg, j, seed_q, -99)
            plan = []  # (local parent, new star)
            for _ in range(rnd.choice(grow)):
                options = []
                for _ in range(400):
                    xl = len(plan) if rnd.random() < 0.7 else rnd.randrange(len(plan) + 1)
                    base = S['stars'][k0 + xl]
                    ang, dd = rnd.uniform(0, 2 * math.pi), rnd.uniform(0.09, 0.2)
                    q = (base[0] + dd * math.cos(ang), base[1] + dd * math.sin(ang))
                    if in_spawn(rg, q) and hard_ok(rg, j, q) and line_ok(rg, j, k0 + xl, q):
                        options.append((score(rg, j, q) - 2 * near(q), q, xl))
                if not options:
                    break
                _, q, xl = max(options, key=lambda o: o[0])
                place(rg, j, q, -99, k0 + xl)
                plan.append((xl, q))
            unplace(rg, j, k0)
            if len(plan) >= 2:  # keep it: place it for good
                fig = (max(S['fig']) + 1) if S['fig'] else 0
                place(rg, j, seed_q, fig)
                for xl, q in plan:
                    k = place(rg, j, q, fig, k0 + xl)
                    deg[(rg, j, k0 + xl)] += 1
                    deg[(rg, j, k)] += 1
                return True
        return False

    def fill_gaps(today=True, grow=(2, 3)):
        """In each of the five pictures the biggest gaps, each filled if a small figure fits;
        `today`: also with a figure in today's sky (set 0); `grow`: stars it may take on."""
        gap_figures, gap_tries = 0, 0
        for L in range(CYCLE):
            tried = []
            for _ in range(8):
                d, qg = biggest_gap(L, tried)
                if qg is None or d < 0.13:
                    break
                tried.append(qg)
                # the region it lies in, and a neighbour whose figures may reach over their lines to it
                owners = [r_ for r_ in [region_of(qg)] + regions if r_ is not None and (r_ == region_of(qg) or g.fits_region(r_, qg))]
                owners = list(dict.fromkeys(owners))
                if not owners:
                    continue
                gap_tries += 1
                done_here = False
                for rg in owners:
                    # the set large in this picture, or the one middle-sized, or the grey one
                    for j, steps in ((L, 0), ((L + 1) % CYCLE, 1), ((L + 2) % CYCLE, 2)):
                        if (today or j) and try_fill(rg, j, steps, qg, d, grow):
                            gap_figures += 1
                            done_here = True
                            break
                    if done_here:
                        break
        return gap_figures, gap_tries

    HARD, HARD_NB = [0.064, 0.064, 0.025], [0.085, 0.07, 0.03]  # gap figures: a little closer, still within the rules
    gap_figures, gap_tries = fill_gaps()
    say(f'disc {disc}: {gap_figures} small figures put into {gap_tries} of the last gaps')

    # figures with fewer than 3 stars (a seed that could not grow) are dropped
    parent, size = {}, {}
    for rg in regions:
        for j, S in made[rg].items():
            figsize = defaultdict(int)
            for f in S['fig']:
                figsize[f] += 1
            for k in range(S['fixed'], len(S['stars'])):
                parent[(rg, j, k)] = (rg, j, k)
                size[(rg, j, k)] = figsize[S['fig'][k]]

    def find(x):
        return x
    # figures: each tree of new stars one figure; stars still alone (or in pairs) dropped
    for rg in regions:
        for j, S in made[rg].items():
            keep = list(range(S['fixed']))
            comp_of = {}
            for k in range(S['fixed'], len(S['stars'])):
                if size[(rg, j, k)] >= FIG_MIN:
                    keep.append(k)
            remap = {k: i for i, k in enumerate(keep)}
            first = max(S['fig'][:S['fixed']]) + 1 if S['fixed'] else 0
            figs = []
            for k in keep:
                if k < S['fixed']:
                    figs.append(S['fig'][k])
                else:
                    root = S['fig'][k]
                    if root not in comp_of:
                        comp_of[root] = first + len(comp_of)
                    figs.append(comp_of[root])
            dropped = len(S['stars']) - len(keep)
            S['stars'] = [S['stars'][k] for k in keep]
            S['ages'] = [[S['ages'][a][k] for k in keep] for a in range(3)]
            S['lines'] = [(remap[u], remap[v]) for u, v in S['lines'] if u in remap and v in remap]
            S['fig'] = figs
            S['fixed'] = len([k for k in keep if k < S['fixed']])
            if 'labels' in S:
                S['labels'] += [None] * (max(figs) + 1 - len(S['labels']))
            S['dropped'] = dropped

    # The seeds dropped just now were counted as filled sky by the gap pass above, so where one
    # lay the sky can be empty (2026-12-06: the middle of Roads & Ruins at its fourth sky). Look
    # again without them. This only adds figures at the end of their sets: every star made
    # before keeps its place and number (stories are stored by them), and none to today's sky
    # (set 0): stories stored before openings fill it, and a region they filled opens.
    for grid in (*stars, *segs, every_star, every_seg):
        grid.cells.clear()
    for rg in regions:
        for j, S in made[rg].items():
            for k in range(len(S['stars'])):
                for a in range(3):
                    stars[level_of(j, a)].add_point(S['ages'][a][k], (rg, j, a, k))
                    every_star.add_point(S['ages'][a][k], (rg, j, a, k))
            for u, v in S['lines']:
                for a in range(3):
                    segs[level_of(j, a)].add_seg(S['ages'][a][u], S['ages'][a][v], (rg, j))
                    every_seg.add_seg(S['ages'][a][u], S['ages'][a][v], (rg, j))
    known = {(rg, j): (max(S['fig']) + 1 if S['fig'] else 0, len(S['stars'])) for rg in regions for j, S in made[rg].items()}
    # (as large as the room allows, up to 6 stars: these were too small at 3-4)
    after_figures, after_tries = fill_gaps(today=False, grow=(4, 5))
    say(f'disc {disc}: {after_figures} more small figures put into {after_tries} gaps the dropped seeds left')

    # Those small figures (3-4 stars) are joined to a figure of their set nearby where one more
    # line keeps every rule at all three sizes - the shortest first, up to FIG_MAX stars. Only
    # they are joined into another (their numbers aren't stored anywhere yet); a figure from
    # before may take one on, its own stars keeping their numbers.
    def join_ok(rg, j, x, y):
        S = made[rg][j]
        for a in range(3):
            A, B = S['ages'][a][x], S['ages'][a][y]
            L = level_of(j, a)
            box = (min(A[0], B[0]) - 0.08, min(A[1], B[1]) - 0.08, max(A[0], B[0]) + 0.08, max(A[1], B[1]) + 0.08)
            for (c, d), item in segs[L].near(*box):
                if item[0] == rg and g.crosses(A, B, c, d):
                    return False
            for (c, d), item in every_seg.near(*box):
                if item[0] != rg and g.crosses(A, B, c, d):
                    return False
            for p, (org, oj, oa, ok) in stars[L].near(*box):
                if org == rg and not (oj == j and ok in (x, y)) and g.seg_dist(p, A, B) < LINE_GAP[a]:
                    return False
            for p, (org, oj, oa, ok) in every_star.near(*box):
                if org != rg and g.seg_dist(p, A, B) < NB_LINE[max(a, oa)]:
                    return False
        return True

    joined = 0
    for rg in regions:
        for j, S in made[rg].items():
            first_new, first_star = known[(rg, j)]
            if len(S['stars']) == first_star:
                continue
            while True:
                degree = defaultdict(int)
                for u, v in S['lines']:
                    degree[u] += 1
                    degree[v] += 1
                size = defaultdict(int)
                for f in S['fig']:
                    size[f] += 1
                best, pairs = None, []
                for v in range(first_star, len(S['stars'])):
                    b = S['fig'][v]
                    if b < first_new or degree[v] >= 3:
                        continue
                    for u in range(len(S['stars'])):
                        a = S['fig'][u]
                        if a == b or degree[u] >= 3 or size[a] + size[b] > FIG_MAX:
                            continue
                        d = math.hypot(S['stars'][u][0] - S['stars'][v][0], S['stars'][u][1] - S['stars'][v][1])
                        if d <= EMAX and (best is None or d < best[0]) and join_ok(rg, j, u, v):
                            best = (d, u, v, None)
                        if 0.15 < d <= 2 * EMAX and size[a] + size[b] < FIG_MAX:
                            pairs.append((d, u, v))
                if best is None:
                    # no straight line: a star between them, joined to both (two shorter lines
                    # can pass what one can't)
                    for d, u, v in sorted(pairs)[:12]:
                        U, V = S['stars'][u], S['stars'][v]
                        ux, uy = (V[0] - U[0]) / d, (V[1] - U[1]) / d
                        tried = []
                        for _ in range(160):
                            t, n = rnd.uniform(0.3, 0.7), rnd.uniform(-0.14, 0.14)
                            q = (U[0] + ux * d * t - uy * n, U[1] + uy * d * t + ux * n)
                            du, dv = math.hypot(q[0] - U[0], q[1] - U[1]), math.hypot(q[0] - V[0], q[1] - V[1])
                            if 0.1 <= du <= EMAX and 0.1 <= dv <= EMAX and in_spawn(rg, q) and hard_ok(rg, j, q) and line_ok(rg, j, u, q):
                                tried.append((score(rg, j, q) - 2 * (du + dv), q, du + dv))
                        for _, q, length in sorted(tried, key=lambda c: -c[0])[:6]:
                            k0 = len(S['stars'])
                            place(rg, j, q, -99, u)
                            fits = join_ok(rg, j, k0, v)
                            unplace(rg, j, k0)
                            if fits:
                                best = (length, u, v, q)
                                break
                        if best:
                            break
                if best is None:
                    break
                _, u, v, q = best
                a, b = S['fig'][u], S['fig'][v]
                keep, gone = (a, b) if a < b else (b, a)
                if q is not None:  # the star between them, joined to u; then on to v below
                    u = place(rg, j, q, keep, u)
                S['fig'] = [keep if f == gone else f for f in S['fig']]
                S['lines'].append((u, v))
                for age in range(3):
                    segs[level_of(j, age)].add_seg(S['ages'][age][u], S['ages'][age][v], (rg, j))
                    every_seg.add_seg(S['ages'][age][u], S['ages'][age][v], (rg, j))
                joined += 1
            # the new figures' numbers again without holes, and their stars listed so that each
            # touches an earlier one of its figure (the order stories take them in)
            ids = sorted(set(S['fig'][first_star:]) - set(range(first_new)))
            renumber = {f: first_new + i for i, f in enumerate(ids)}
            S['fig'] = [renumber.get(f, f) for f in S['fig']]
            nbr = defaultdict(list)
            for u, v in S['lines']:
                nbr[u].append(v)
                nbr[v].append(u)
            order = []
            for f in sorted(set(S['fig'][first_star:])):
                tail = [k for k in range(first_star, len(S['stars'])) if S['fig'][k] == f]
                old = [k for k in range(first_star) if S['fig'][k] == f]
                start = [k for k in tail if any(n in old for n in nbr[k])] if old else tail[:1]
                seen, queue = set(start), list(start)
                while queue:
                    k = queue.pop(0)
                    order.append(k)
                    for n in sorted(nbr[k]):
                        if n >= first_star and n not in seen and S['fig'][n] == f:
                            seen.add(n)
                            queue.append(n)
            assert sorted(order) == list(range(first_star, len(S['stars']))), (rg, j)
            index = list(range(first_star)) + order
            where = {k: i for i, k in enumerate(index)}
            S['stars'] = [S['stars'][k] for k in index]
            S['fig'] = [S['fig'][k] for k in index]
            S['ages'] = [[S['ages'][age][k] for k in index] for age in range(3)]
            S['lines'] = [(where[u], where[v]) for u, v in S['lines']]
    say(f'disc {disc}: {joined} of them joined to a figure nearby')
    for rg in regions:
        for j, S in made[rg].items():
            if 'labels' in S and S['fig']:
                S['labels'] += [None] * (max(S['fig']) + 1 - len(S['labels']))
    for rg in regions:
        say(f"{rg}: figures per set {[max(made[rg][j]['fig']) + 1 if made[rg][j]['fig'] else 0 for j in range(CYCLE)]}, "
            f"stars {[len(made[rg][j]['stars']) for j in range(CYCLE)]}, dropped {[made[rg][j]['dropped'] for j in range(CYCLE)]}")
    return disc, {rg: [made[rg][j] for j in range(CYCLE)] for rg in regions}, log


if __name__ == '__main__':
    from multiprocessing import Pool
    with Pool(2) as pool:
        results = pool.map(build_disc, (0, 1))
    designs = {}
    for disc, sets, log in results:
        designs.update(sets)
    g.state_sets = g.state_sets_grow
    for disc in (0, 1):
        for n in range(CYCLE):
            print('disc', disc, 'level', n, g.check_state(disc, n, designs), flush=True)
    (OUT / 'sky-designs.pkl').write_bytes(pickle.dumps(designs))
    import export_sky
    export_sky.export(designs, OUT / 'sky-generated.json')
