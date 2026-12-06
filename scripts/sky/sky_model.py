"""The geometry the sky generator works with (generate_sky.py): today's sky, the regions, the
shrink rules, the one-time nudge of today's figures. Grown during the design of the openings
(2026-12), so it still holds code of earlier models that generate_sky.py doesn't use.

Sky openings, model 11: model 10 with an even sky. Each figure starts at the most
open place of its region and grows where there is most room; sets take figures
while they fit (outer 2-4, centre 3-5), and today's figures get extra figures in
their holes (only added, never removed). The centre also has curled figures (a
C, a spiral, a hook) that curl into each other's gaps toward the middle.

Model 10: the opposite way. Level n shows set (n + a) mod CYCLE at
a = 0 large, 1 middle (shrunk once), 2 grey (shrunk twice; outer regions: halved
straight to the rim, the centre: zoomed by K_IN toward the middle). Each opening
the large go, the others grow a step, new grey come; after CYCLE openings the
sky is the start again. Set 0 = today's figures (the centre: its birth sign, a
bit out of the middle, and two small figures). Life places ignored (IGNORE_LIFE).

python3 gen12.py OUTDIR 1.0 straight

Model 9. Outer regions: at each opening every star halves its
distance to the rim (MODE 'arm': along its curved arm, 'straight': straight out);
new figures as big as today's in the freed band by the circle, a little over it.
Centre: a new starter of three banana figures (a Y or X now and then) round a
free middle; each opening zooms it by K_IN toward the middle and three new
bananas come in the freed band; after CYCLE openings the starter comes back.
Life stars never move.

python3 gen10.py OUTDIR 1.0 arm|straight

Model 8: the funnel, a cycle of CYCLE sets. Level n shows set
(n - age) mod CYCLE at ages 0 (full size), 1 (smaller), 2 (grey), from the start
on: today's sky already holds sets 4 and 3 small in the gaps of today's figures,
and after CYCLE openings the sky is the start again. Made backwards (4, 3, 2, 1),
each set checked against every set it ever shares the sky with.

Model 7: per opening first shrink in place (round the region's
own middle), then move outward, then turn as far as it fits; then new figures,
as big as today's. Otherwise as model 6.

Model 6: the zoom, in regions a bit larger than their painted
lines (REGION_MARGIN over the side borders and the circle; only the outer rim is
final). Today's sky keeps its rules exactly (the nudge may not break them).

Model 5: the zoom. At each opening a region's stars are all
zoomed smaller by K, the same for every star, so figures keep their shape: the
centre toward its middle, an outer region turned and moved outward to fit its
narrowing spiral arm (a few stars may cross a little into the next region).
Fitted per region on today's figures (zoom-fit.json). New figures wherever free.

Model 4: one squeeze for all, new figures wherever there is room.

Every opening moves all of a region's stars one step: outer regions along their
lines, f -> 1 - K(1 - f) (outward and turning toward the far end), the centre
r -> K_IN r. A new set goes anywhere free: the freed strip, between the moved
figures, where hidden sets were. Checked against its own region at the ages it
meets it and against every set of the other regions of its disc at every age
(levels differ per region). Old notes of model 3 follow.


A region's sets travel through three slots: the newest (by the circle and the
side next to the neighbour region), the middle, the oldest (grey) by the rim
and the far end. Outer regions travel along lines in the region's own
coordinates (u across, s outward), direction (RHO, 1): outward and turning
toward the far end. Inner circle: toward the centre. Positions along a line
are its fraction f (0 where it enters the region, 1 where it leaves); the slots
are f in [0, A], [A, A+B], [A+B, 1] (B = K*A, last = K*K*A), so the three
always fill the region. Life places never move.

python3 gen.py OUTDIR [RHO]
"""
import cmath, json, math, os, random, sys, zlib
from pathlib import Path

SKY = json.loads(Path(__file__).with_name('sky-before-openings.json').read_text())  # today's sky, before openings
CORE, TWIST = SKY['core'], SKY['twist']
REG = {r['group']: r for r in SKY['regions']}
C = (90 - CORE) / 90
K = 0.7
CYCLE = 5
EDGE_HI, REACH = 0.26, 0.5  # new figures as big as today's (smaller only if they don't fit)
A = 1 / (1 + K + K * K)
B = K * A
RHO = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
MODE = sys.argv[3] if len(sys.argv) > 3 else 'arm'
K_IN = float(os.environ.get('K_IN', '0.7'))  # the centre zooms by this per opening
F_OUT = float(os.environ.get('F_OUT', '0.5'))  # outer regions: the share of the distance to the rim kept per step

# Gaps per age (0 newest, 1 middle, 2 grey).
STAR = [0.084, 0.062, 0.042]
LINE = [0.055, 0.042, 0.028]
LIFE = [0.075, 0.065, 0.05]
LIFE_LINE = [0.045, 0.04, 0.03]
# In the centre the shrinking figures pass closer by the life stars (never onto them):
# the centre signs' life stars lie in the rings the figures shrink through.
LIFE_CENTRE = [0.075, 0.03, 0.025]
LIFE_LINE_CENTRE = [0.045, 0.02, 0.015]
if os.environ.get('CENTRE_GAPS') == 'full':  # the centre keeps today's margins too
    LIFE_CENTRE, LIFE_LINE_CENTRE = [0.075, 0.065, 0.05], [0.045, 0.04, 0.03]
OTHER_FIG = 0.084  # figures of one set may reach into each other, as close as any two stars
NB_STAR, NB_LINE = 0.1, 0.07  # from another region's stars and lines: more room  # between stars of different figures of one new set, age 0


# ---------- coordinates ----------
def to_xy(lon, lat):
    r, a = (90 - abs(lat)) / 90, math.radians(lon)
    return (math.sin(a) * r, -math.cos(a) * r)


def to_lonlat(p, disc):
    r = math.hypot(*p)
    lon = math.degrees(math.atan2(p[0], -p[1])) % 360
    return lon, (1 if disc == 0 else -1) * 90 * (1 - r)


def us_of(rg, p):
    r = math.hypot(*p)
    lon = math.degrees(math.atan2(p[0], -p[1])) % 360
    s = (r - C) / (1 - C)
    du = ((lon - TWIST * s - REG[rg]['from'] + 180) % 360) - 180
    return du / 120, s


def xy_of(rg, u, s):
    lon = REG[rg]['from'] + 120 * u + TWIST * s
    r = C + (1 - C) * s
    a = math.radians(lon)
    return (math.sin(a) * r, -math.cos(a) * r)


def inner(rg):
    return REG[rg]['from'] is None


# ---------- the travel ----------
def line_of(rg, p):
    """(start, length, f) of the line through p; inner: (theta, None, f)."""
    if inner(rg):  # parallel lines across the circle, drifting toward DRIFT[rg]
        dx, dy = math.sin(DRIFT[rg]), -math.cos(DRIFT[rg])
        tt, w = p[0] * dx + p[1] * dy, p[0] * dy - p[1] * dx
        h = math.sqrt(max(C * C - w * w, 1e-12))
        return w, h, min(max((tt + h) / (2 * h), 0.0), 1.0)
    u, s = us_of(rg, p)
    u = min(max(u, 0.0), 1.0)
    s = min(max(s, 0.0), 1.0)
    back = min(s, u / RHO) if RHO > 0 else s
    fwd = min(1 - s, (1 - u) / RHO) if RHO > 0 else 1 - s
    L = back + fwd
    return (u - RHO * back, s - back), L, (back / L if L > 1e-9 else 0)


def at_f(rg, line, f):
    start, L, _ = line
    if inner(rg):
        dx, dy = math.sin(DRIFT[rg]), -math.cos(DRIFT[rg])
        tt = -L + 2 * L * f
        return (tt * dx + start * dy, tt * dy - start * dx)
    t = f * L
    return xy_of(rg, start[0] + RHO * t, start[1] + t)


FIRST = 0.3  # the first two openings: the 30% rule (today's set x0.7, then x0.49)


def layout(n):
    """The slots at opening n, newest first, as ranges of f."""
    if n == 0:
        return [(0, 1)]
    if n == 1:
        return [(0, FIRST), (FIRST, 1)]
    if n == 2:
        return [(0, FIRST), (FIRST, FIRST + K * FIRST), (FIRST + K * FIRST, 1)]
    return [(0, A), (A, A + B), (A + B, 1)]


def slot_f(j, age, f):
    """f at age 0 -> f at this age: the same squeeze for every star."""
    return 1 - K ** age * (1 - f)


def aged(rg, j, age, p):
    if age == 0:
        return p
    if inner(rg):
        k = K_IN ** age
        return (p[0] * k, p[1] * k)
    f = F_OUT ** age  # each opening keeps this share of the distance to the rim (0.5: halves it)
    if MODE == 'arm':
        u, s = us_of(rg, p)
        return xy_of(rg, u, 1 - (1 - s) * f)
    r = math.hypot(*p)
    k = (1 - (1 - r) * f) / r
    return (p[0] * k, p[1] * k)
    line = line_of(rg, p)
    return at_f(rg, line, slot_f(j, age, line[2]))


# ---------- geometry ----------
def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def crosses(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    d1, d2, d3, d4 = o(c, d, a), o(c, d, b), o(a, b, c), o(a, b, d)
    return (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0) and min(abs(d1), abs(d2), abs(d3), abs(d4)) > 1e-12


# ---------- today's sky ----------
FIGS = []  # {region, disc, stars xy, lines, sign}
LIFE_PLACES = {0: [], 1: []}  # disc -> [(xy, region, sign)]
import os
CENTRE_LIFE = os.environ.get('CENTRE_LIFE', 'on')  # 'off': the centre signs' life places left out (to be moved)
for f in SKY['figures']:
    rg = f['region']
    disc = REG[rg]['disc']
    FIGS.append({'region': rg, 'disc': disc, 'stars': [to_xy(*s) for s in f['stars']], 'lines': f['lines'], 'sign': f.get('birthsign')})
    for lp in f.get('lifePlaces', []):
        if CENTRE_LIFE == 'off' and REG[rg]['from'] is None:
            continue
        LIFE_PLACES[disc].append((to_xy(*lp), rg, f.get('birthsign')))
if os.environ.get('IGNORE_LIFE') == '1':
    LIFE_PLACES = {0: [], 1: []}
# The centre signs' life stars at their new places (place_life.py), if given.
if os.environ.get('CENTRE_LIFE_FILE'):
    _placed = json.loads(Path(os.environ['CENTRE_LIFE_FILE']).read_text())
    for _d in (0, 1):
        LIFE_PLACES[_d] = [x for x in LIFE_PLACES[_d] if REG[x[1]]['from'] is not None]
    for _sign, _v in _placed.items():
        LIFE_PLACES[REG[_v['region']]['disc']] += [(tuple(_q), _v['region'], _sign) for _q in _v['places']]


# The wheel's seam: the ray from the centre that cuts no line of today's inner
# figures and keeps furthest from their stars.
SEAM = {}
for _rg in REG:
    if REG[_rg]['from'] is not None:
        continue
    _stars = [s for f in FIGS if f['region'] == _rg for s in f['stars']]
    _segs = [(f['stars'][a], f['stars'][b]) for f in FIGS if f['region'] == _rg for a, b in f['lines']]
    _best = None
    for _deg in range(360):
        _a = math.radians(_deg)
        _ray = ((0, 0), (math.sin(_a) * C, -math.cos(_a) * C))
        if any(crosses(_ray[0], _ray[1], x, y) for x, y in _segs):
            continue
        _clear = min(seg_dist(s, *_ray) for s in _stars)
        if _best is None or _clear > _best[0]:
            _best = (_clear, _a)
    SEAM[_rg] = _best[1] if _best else 0.0
    pass  # print(f'# seam {_rg}: {math.degrees(SEAM[_rg]):.0f} deg, clear {(_best or [0])[0]:.3f}', file=sys.stderr)


DRIFT = {rg: 0.0 for rg in REG}
DRIFT['Uncharted'] = math.radians(135)
DRIFT['Crown & Song'] = math.radians(270)  # the inner circles' drift, radians clockwise from the top


# ---------- the zoom per region ----------
CAP_INNER, ITERS = 0.09, 9000  # how far the one nudge may move a centre star; its steps
REGION_MARGIN = 0.08  # how far a region's stars may lie over its painted lines (not the rim)
RIM = 0.045  # the outer rim is final


def zoom_cost(rg, stars, a, b):
    pen, out = 0.0, 0.0
    life = [p for p, _, _ in LIFE_PLACES[REG[rg]['disc']]]
    for age in (1, 2):
        for z in stars:
            w = z
            for _ in range(age):
                w = a * w + b
            r = abs(w)
            pen += 50 * max(0.0, r - (1 - RIM))
            u, s = us_of(rg, (w.real, w.imag))
            over = max(0.0, C - r, -u * math.radians(120) * r, (u - 1) * math.radians(120) * r)
            pen += 3 * max(0.0, over - REGION_MARGIN)
            pen += 2 * sum(max(0.0, LIFE[age] - dist((w.real, w.imag), lp)) for lp in life)
            out += s
    return pen - 0.01 * out / len(stars)


def region_middle(rg):
    """The middle of a curved region's area."""
    pts, w = [], []
    for a in range(41):
        for b in range(41):
            q = xy_of(rg, a / 40, b / 40)
            pts.append(q); w.append(math.hypot(*q))  # area grows with the radius
    W = sum(w)
    return complex(sum(q[0] * x for q, x in zip(pts, w)) / W, sum(q[1] * x for q, x in zip(pts, w)) / W)


def step_of(rg, turn, out):
    """Shrink by K round the middle c, move out along c's direction, turn round the disc centre."""
    c = region_middle(rg)
    e = c / abs(c)
    rot = cmath.exp(1j * turn)
    return K * rot, rot * ((1 - K) * c + out * e)


def fit_zoom(rg):
    stars = [complex(*p) for f in FIGS if f['region'] == rg for p in f['stars']]
    best = None
    for i in range(61):
        for k in range(41):
            turn, out = math.radians(i), 0.01 * k
            c = zoom_cost(rg, stars, *step_of(rg, turn, out)) - 1.0 * turn - 0.3 * out
            if best is None or c < best[0]:
                best = (c, turn, out)
    _, turn, out = best
    a, b = step_of(rg, turn, out)
    pen = zoom_cost(rg, stars, a, b) + 0.01  # without the outward tie-break, roughly
    return {'turn': turn, 'out': out, 'pen': round(pen, 4)}


_fit_file = Path(__file__).with_name(f'zoom-fit8-{K}.json')
_fits = json.loads(_fit_file.read_text()) if _fit_file.exists() else {}
ZOOM = {}
for _rg in REG:
    if inner(_rg):
        ZOOM[_rg] = (complex(K_IN, 0), 0j)
        continue
    if _rg not in _fits:
        _fits[_rg] = fit_zoom(_rg)
        _fit_file.write_text(json.dumps(_fits, indent=1))
    ZOOM[_rg] = step_of(_rg, _fits[_rg]['turn'], _fits[_rg]['out'])


def over_by(rg, q):
    """How far q lies outside the painted region (0 inside), and whether it is past the rim."""
    r = math.hypot(*q)
    if r > 1 - RIM:
        return 9.0
    if inner(rg):
        return max(0.0, (r - C) * REGION_MARGIN / OVER_CIRCLE)
    u = us_of(rg, q)[0]
    arc = math.radians(120) * r
    return max(0.0, (C - r) * REGION_MARGIN / OVER_CIRCLE, -u * arc, (u - 1) * arc)


def fits_region(rg, q):
    """In the region made a bit larger: at most REGION_MARGIN over its lines, never past the rim."""
    return over_by(rg, q) <= REGION_MARGIN


PULL = float(os.environ.get('PULL', '1'))  # today's outer figures keep this share of their distance from the circle


def pulled(p):
    """Toward the centre circle: the distance from it times PULL, the angle kept."""
    r = math.hypot(*p)
    if r <= C or PULL == 1:
        return p
    k = (C + (r - C) * PULL) / r
    return (p[0] * k, p[1] * k)


def to_circle(pts, gap=0.025):
    """A figure moved as a whole, its shape kept, straight toward the centre circle until
    its innermost star lies just outside the circle line."""
    cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    d = math.hypot(cx, cy)
    ex, ey = cx / d, cy / d
    lo, hi = 0.0, d
    for _ in range(40):  # how far in: the innermost star at C + gap
        mid = (lo + hi) / 2
        if min(math.hypot(p[0] - ex * mid, p[1] - ey * mid) for p in pts) > C + gap:
            lo = mid
        else:
            hi = mid
    return [(p[0] - ex * lo, p[1] - ey * lo) for p in pts]


def set0(rg):
    figs = [g for g in FIGS if g['region'] == rg]
    stars, lines, fig_of = [], [], []
    for i, g in enumerate(figs):
        o = len(stars)
        pts = list(g['stars']) if inner(rg) else [pulled(q) for q in g['stars']]
        if g['sign'] and not inner(rg):  # the birth sign starts by the circle line, where it leaves the sky
            pts = to_circle(pts)
        stars += pts
        fig_of += [i] * len(g['stars'])
        lines += [(o + a, o + b) for a, b in g['lines']]
    return {'kind': 'full', 'j': 0, 'stars': stars, 'lines': lines, 'fig': fig_of}



# ---------- today's figures: one nudge, so their journey stays clear ----------
GAP0 = {'star': 0.084, 'line': 0.055, 'life': 0.09, 'life_line': 0.07}  # tests/test_sky.py


def gaps(age):
    if age == 0:
        return GAP0
    return {'star': STAR[age], 'line': LINE[age], 'life': LIFE[age], 'life_line': LIFE_LINE[age]}


def penalty(rg, stars, lines, life, fixed, ages=range(3)):
    """How far today's set misses the rules at ages 0-2, and which stars miss.
    fixed: per age, the neighbours' stars and lines (any age) to keep off."""
    pen, bad = 0.0, set()
    for age in ages:
        G = gaps(age)
        P = [aged(rg, 0, age, q) for q in stars]
        for i in range(len(P)):
            for k in range(i + 1, len(P)):
                d = dist(P[i], P[k])
                if d < G['star']:
                    pen += G['star'] - d; bad |= {i, k}
            for lp in life:
                d = dist(P[i], lp)
                if d < G['life']:
                    pen += G['life'] - d; bad.add(i)
            for o in fixed[0]:
                d = dist(P[i], o)
                if d < NB_STAR:
                    pen += NB_STAR - d; bad.add(i)
            for x, y in fixed[1]:
                d = seg_dist(P[i], x, y)
                if d < NB_LINE:
                    pen += NB_LINE - d; bad.add(i)
        for a, b in lines:
            for i in range(len(P)):
                if i in (a, b):
                    continue
                d = seg_dist(P[i], P[a], P[b])
                if d < G['line']:
                    pen += G['line'] - d; bad |= {i, a, b}
            for lp in life:
                d = seg_dist(lp, P[a], P[b])
                if d < G['life_line']:
                    pen += G['life_line'] - d; bad |= {a, b}
            for x, y in fixed[1]:
                if crosses(P[a], P[b], x, y):
                    pen += 0.02 + min(seg_dist(P[a], x, y), seg_dist(P[b], x, y)); bad |= {a, b}
        for m in range(len(lines)):
            for n in range(m + 1, len(lines)):
                a, b = lines[m]; c, d2 = lines[n]
                if {a, b} & {c, d2}:
                    continue
                if crosses(P[a], P[b], P[c], P[d2]):
                    pen += 0.02 + min(seg_dist(P[a], P[c], P[d2]), seg_dist(P[b], P[c], P[d2]), seg_dist(P[c], P[a], P[b]), seg_dist(P[d2], P[a], P[b]))
                    bad |= {a, b, c, d2}
    return pen, bad


def relax_set0(rg, others):
    """Nudge today's stars (seeded, the least that works) until ages 0-2 keep the rules."""
    S = set0(rg)
    disc = REG[rg]['disc']
    life = [q for q, _, _ in LIFE_PLACES[disc]]
    fixed = [[], []]
    for org, S2 in others.items():
        for age in range(3):
            Q = [aged(org, 0, age, q) for q in S2['stars']]
            fixed[0] += Q
            fixed[1] += [(Q[a], Q[b]) for a, b in S2['lines']]
    rnd = random.Random(zlib.crc32(rg.encode()) % 1000)
    start = list(S['stars'])
    stars = list(start)
    pen, bad = penalty(rg, stars, S['lines'], life, fixed)
    pen0 = penalty(rg, stars, S['lines'], life, fixed, ages=(0,))[0]  # today's sky as it is
    for it in range(ITERS):
        if pen == 0:
            break
        i = rnd.choice(sorted(bad))
        step = 0.004 + 0.008 * rnd.random()
        ang = rnd.uniform(0, 2 * math.pi)
        q = (stars[i][0] + step * math.cos(ang), stars[i][1] + step * math.sin(ang))
        if dist(q, start[i]) > (CAP_INNER if inner(rg) else 0.06):
            continue
        trial = stars[:i] + [q] + stars[i + 1:]
        p2, b2 = penalty(rg, trial, S['lines'], life, fixed)
        if p2 < pen and penalty(rg, trial, S['lines'], life, fixed, ages=(0,))[0] <= pen0 + 1e-12:
            stars, pen, bad = trial, p2, b2
    S['stars'] = stars
    S['moved'] = sorted(((dist(a, b), k) for k, (a, b) in enumerate(zip(start, stars)) if dist(a, b) > 1e-9), reverse=True)
    S['left'] = pen
    return S

# ---------- the generator ----------
def in_slot(rg, p, j, margin_f=0.03):
    if inner(rg):  # the centre's new figures come in its band by the circle
        return R_IN <= math.hypot(*p) <= R_OUT
    return fits_region(rg, p)


def ok_star(rg, S, q, ages_q, fig, life, others=None):
    if not all(fits_region(rg, ages_q[a]) for a in (1, 2)):
        return False
    for age in range(3):
        qa = ages_q[age]
        if others:
            P, segs = others[age][:2]
            if any(dist(qa, o) < STAR[max(age, 1)] for o in P):
                return False
            if any(seg_dist(qa, a, b) < LINE[max(age, 1)] for a, b in segs):
                return False
            if len(others[age]) > 2:  # another region's figures
                nP, nS = others[age][2:]
                if any(dist(qa, o) < NB_STAR for o in nP):
                    return False
                if any(seg_dist(qa, a, b) < NB_LINE for a, b in nS):
                    return False
        for j, pa in enumerate(S['ages'][age]):
            need = STAR[age]
            if age == 0 and S['fig'][j] != fig:
                need = OTHER_FIG
            if dist(qa, pa) < need:
                return False
        for (i, j) in S['lines']:
            a, b = S['ages'][age][i], S['ages'][age][j]
            if seg_dist(qa, a, b) < LINE[age]:
                return False
        for lp in life:
            if dist(qa, lp) < (LIFE_CENTRE if inner(rg) else LIFE)[age]:
                return False
    return True


def ok_line(rg, S, i, j, life, others=None):
    for age in range(3):
        a, b = S['ages'][age][i], S['ages'][age][j]
        if others:
            P, segs = others[age][:2]
            if any(seg_dist(o, a, b) < LINE[max(age, 1)] for o in P):
                return False
            if any(crosses(a, b, x, y) for x, y in segs):
                return False
            if len(others[age]) > 2:  # another region's figures
                nP, nS = others[age][2:]
                if any(seg_dist(o, a, b) < NB_LINE for o in nP):
                    return False
                if any(crosses(a, b, x, y) for x, y in nS):
                    return False
        for k, p in enumerate(S['ages'][age]):
            if k in (i, j):
                continue
            if seg_dist(p, a, b) < LINE[age]:
                return False
        for (x, y) in S['lines']:
            if {x, y} & {i, j}:
                continue
            if crosses(a, b, S['ages'][age][x], S['ages'][age][y]):
                return False
        for lp in life:
            if seg_dist(lp, a, b) < (LIFE_LINE_CENTRE if inner(rg) else LIFE_LINE)[age]:
                return False
    return True


def random_point(rg, rnd, j):
    top = layout(j)[0][1]
    if inner(rg):
        while True:
            r = math.sqrt(rnd.uniform(R_IN ** 2, R_OUT ** 2))
            a = rnd.uniform(0, 2 * math.pi)
            p = (math.sin(a) * r, -math.cos(a) * r)
            if in_slot(rg, p, j):
                return p
    while True:
        u, s = rnd.uniform(-0.15, 1.15), rnd.uniform(-0.15, 1.0)
        p = xy_of(rg, u, s)
        if in_slot(rg, p, j):
            return p


def openness(rg, q, S, life, others, j):
    worst = 9
    for age in range(3):
        qa = aged(rg, j, age, q)
        for o in life + others[age][0] + S['ages'][age]:
            worst = min(worst, dist(qa, o))
    return worst


def room_of(S, others):
    """How much room a point has in the sky its set is large in: the distance to the
    nearest star there (the set's own and what shares the sky with it)."""
    pts = S['ages'][0] + others[0][0] + (others[0][2] if len(others[0]) > 2 else [])

    def room(q):
        return min((dist(q, p) for p in pts if abs(p[0] - q[0]) < 0.4 and abs(p[1] - q[1]) < 0.4), default=0.4)
    return room


def make_set(rg, seed, nfig, others, j, counts=None, nmin=None, start=None):
    """Figures as big as today's where the sky is emptiest: nfig at most, at least nmin
    (all of them if not given); start: a set to add them to."""
    rnd = random.Random(seed)
    disc = REG[rg]['disc']
    life = [p for p, _, _ in LIFE_PLACES[disc]]
    S = start if start is not None else {'kind': 'slot', 'j': j, 'stars': [], 'lines': [], 'fig': [], 'ages': [[], [], []]}
    first = max(S['fig']) + 1 if S['fig'] else 0
    need = nfig if nmin is None else nmin

    def add(q, fig):
        S['stars'].append(q)
        S['fig'].append(fig)
        for a in range(3):
            S['ages'][a].append(aged(rg, j, a, q))
        return len(S['stars']) - 1

    def drop(n):
        while len(S['stars']) > n:
            S['stars'].pop(); S['fig'].pop()
            for a in range(3):
                S['ages'][a].pop()
        S['lines'] = [(x, y) for x, y in S['lines'] if x < n and y < n]

    for fig in range(first, first + nfig):
        optional = fig - first >= need
        room = room_of(S, others)
        for attempt in range(40 if optional else 150):
            base = len(S['stars'])
            want = counts[fig] if counts and fig < len(counts) else rnd.randint(5, 7)  # not too long
            cands = [random_point(rg, rnd, j) for _ in range(120)]
            cands.sort(key=lambda c: -room(c))
            q = rnd.choice(cands[:3])  # among the most open places
            if not ok_star(rg, S, q, [aged(rg, j, a, q) for a in range(3)], fig, life, others):
                continue
            mine = [add(q, fig)]
            stuck = 0
            while len(mine) < want and stuck < 60:
                parent = mine[-1] if rnd.random() < 0.7 else rnd.choice(mine)  # mostly onward: winding
                opts = []
                for _ in range(12):
                    ang, d = rnd.uniform(0, 2 * math.pi), rnd.uniform(0.1, EDGE_HI)
                    q = (S['stars'][parent][0] + d * math.cos(ang), S['stars'][parent][1] + d * math.sin(ang))
                    if in_slot(rg, q, j) and dist(q, S['stars'][mine[0]]) <= REACH:
                        opts.append(q)
                opts.sort(key=lambda q: abs(room(q) - 0.13))  # grow along the neighbours: into each other
                placed = False
                for q in opts[:4]:
                    if not ok_star(rg, S, q, [aged(rg, j, a, q) for a in range(3)], fig, life, others):
                        continue
                    k = add(q, fig)
                    if not ok_line(rg, S, parent, k, life, others):
                        drop(k)
                        continue
                    S['lines'].append((parent, k))
                    mine.append(k)
                    placed = True
                    break
                if not placed:
                    stuck += 1
            if len(mine) < 4:
                drop(base)
                continue
            if rnd.random() < 0.35:  # now and then a closing line
                pairs = [(x, y) for x in mine for y in mine if x < y and (x, y) not in S['lines'] and (y, x) not in S['lines']
                         and dist(S['stars'][x], S['stars'][y]) < 0.28]
                rnd.shuffle(pairs)
                for x, y in pairs[:5]:
                    if ok_line(rg, S, x, y, life, others):
                        S['lines'].append((x, y))
                        break
            break
        else:
            if optional:
                break
            return None
    return S


# ---------- states ----------
def state_sets(rg, n, designs):
    """[(set, age)] visible at opening n."""
    out = []
    for age in range(3):
        j = n - age
        if j < 0:
            continue
        out.append((designs[j], age))
    return out


def positions(rg, S, age):
    if S['kind'] == 'slot':
        return S['ages'][age]
    return [aged(rg, 0, age, p) for p in S['stars']]


def check_state(disc, n, designs_by_region):
    """Smallest gaps among everything visible on a disc with every region at opening n."""
    vis = []  # (region, set index, age, positions, lines, fig)
    for rg, designs in designs_by_region.items():
        if REG[rg]['disc'] != disc:
            continue
        for k, (S, age) in enumerate(state_sets(rg, n, designs)):
            vis.append((rg, k, age, positions(rg, S, age), S['lines'], S['fig']))
    life = [p for p, _, _ in LIFE_PLACES[disc]]
    worst = {'star': 9, 'star_active': 9, 'life': 9, 'cross': 0}
    pts = [(age, p, (rg, k)) for rg, k, age, P, _, _ in vis for p in P]
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            d = dist(pts[i][1], pts[j][1])
            worst['star'] = min(worst['star'], d)
            if pts[i][0] < 2 and pts[j][0] < 2:
                worst['star_active'] = min(worst['star_active'], d)
    for age, p, _ in pts:
        for lp in life:
            worst['life'] = min(worst['life'], dist(p, lp))
    segs = [(P[a], P[b]) for _, _, _, P, L, _ in vis for a, b in L]
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if crosses(*segs[i], *segs[j]):
                worst['cross'] += 1
    return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in worst.items()}


def meets(rg, sets):
    """What a new set (number len(sets)) meets: at age 0 the set before at age 1
    and the one before that at 2; at age 1 the set before at 2."""
    j = len(sets)
    others = []
    for age in range(3):
        P, segs = [], []
        for older in (1, 2):
            k, their_age = j - older, age + older
            if k < 0 or their_age > 2:
                continue
            Q = positions(rg, sets[k], their_age)
            P += Q
            segs += [(Q[a], Q[b]) for a, b in sets[k]['lines']]
        others.append((P, segs))
    return others


def neighbours(rg, all_sets):
    """Every set of the other regions of rg's disc, at every age: (stars, lines)."""
    P, segs = [], []
    for org, sets in all_sets.items():
        if org == rg or REG[org]['disc'] != REG[rg]['disc']:
            continue
        for S in sets:
            for age in range(3):
                Q = positions(org, S, age)
                P += Q
                segs += [(Q[a], Q[b]) for a, b in S['lines']]
    return P, segs


_SAMPLES = {}


def near_region(rg, P, segs, reach=0.12):
    """Only what lies within reach of the region: the rest can't meet it."""
    if rg not in _SAMPLES:
        if inner(rg):
            _SAMPLES[rg] = [(x / 20 * C, y / 20 * C) for x in range(-20, 21) for y in range(-20, 21) if x * x + y * y <= 400]
        else:
            _SAMPLES[rg] = [xy_of(rg, u / 20, s / 20) for u in range(21) for s in range(21)]
    S = _SAMPLES[rg]
    return ([q for q in P if any(dist(q, s) < reach for s in S)],
            [(a, b) for a, b in segs if any(seg_dist(s, a, b) < reach for s in S)])


OVER_CIRCLE = 0.04  # new figures may reach this far over the circle line
R_OUT = C + 0.02  # the centre's band of new figures, a little over the circle
R_IN = K_IN * R_OUT + 0.01  # zoomed once, a set lies inside it: the cycle closes


def polar(ang, r):
    return (math.sin(ang) * r, -math.cos(ang) * r)


def make_banana_set(rg, seed, others, j, counts=None):
    """Three banana figures in the band, one per third of the circle; now and then a
    Y (an arm across the band) or an X (two arms crossing it at one star)."""
    rnd = random.Random(seed)
    life = [p for p, _, _ in LIFE_PLACES[REG[rg]['disc']]]
    S = {'kind': 'slot', 'j': j, 'stars': [], 'lines': [], 'fig': [], 'ages': [[], [], []], 'shapes': []}

    def add(q, fig):
        S['stars'].append(q)
        S['fig'].append(fig)
        for a in range(3):
            S['ages'][a].append(aged(rg, j, a, q))
        return len(S['stars']) - 1

    def drop(n):
        while len(S['stars']) > n:
            S['stars'].pop(); S['fig'].pop()
            for a in range(3):
                S['ages'][a].pop()
        S['lines'] = [(x, y) for x, y in S['lines'] if x < n and y < n]

    theta0 = rnd.uniform(0, 2 * math.pi)
    wants = [counts[f] if counts and f < len(counts) else rnd.randint(6, 9) for f in range(3)]
    gap = 0.3  # between two figures, in radians
    shares = [(2 * math.pi - 3 * gap) * w / sum(wants) for w in wants]  # bigger figures, longer bows
    starts = [theta0 + sum(shares[:f]) + f * gap for f in range(3)]
    for fig in range(3):
        want, maxspan = wants[fig], shares[fig]
        for attempt in range(600):
            base = len(S['stars'])
            rmid = rnd.uniform(R_IN + 0.02, R_OUT - 0.02)
            need_arms = max(0, want - (int(maxspan * rmid / 0.1) + 1))  # too many for one bow
            shape = 'Y' * need_arms if need_arms else rnd.choice(['', 'Y', 'Y', 'X'])
            if len(shape) > 3:
                continue
            arms = 2 if shape == 'X' else len(shape)
            nchain = want - arms
            if nchain < 4:
                continue
            room = maxspan * rmid / (nchain - 1)  # the longest even step that fits the share
            if room < 0.092:
                continue
            gaps = [rnd.uniform(0.092, min(0.14, room)) for _ in range(nchain - 1)]
            mids = list(range(1, nchain - 1))
            rnd.shuffle(mids)
            if shape == 'X':  # room round the crossing star
                m = mids[0]
                gaps[m - 1] = gaps[m] = rnd.uniform(0.14, 0.165)
            span = sum(gaps) / rmid
            if span > maxspan:
                continue
            centre_ang = starts[fig] + maxspan / 2 + rnd.uniform(-1, 1) * (maxspan - span) / 2
            bulge = rnd.uniform(-0.03, 0.03)
            pts, at = [], 0.0
            for k in range(nchain):
                tt = at / sum(gaps)
                r = rmid + bulge * (1 - (2 * tt - 1) ** 2) + rnd.uniform(-0.01, 0.01)
                pts.append(polar(centre_ang - span / 2 + span * tt, r))
                if k < nchain - 1:
                    at += gaps[k]
            lines = [(k, k + 1) for k in range(nchain - 1)]
            if shape == 'X':
                m = mids[0]
                am, rm = math.atan2(pts[m][0], -pts[m][1]), math.hypot(*pts[m])
                dr, dt = rnd.uniform(0.05, 0.062), rnd.uniform(0.06, 0.08)
                for sgn in (1, -1):
                    pts.append(polar(am + sgn * dt / rm, rm + sgn * dr))
                    lines.append((m, len(pts) - 1))
            else:
                for b in range(arms):
                    m = mids[b % len(mids)]
                    am, rm = math.atan2(pts[m][0], -pts[m][1]), math.hypot(*pts[m])
                    side = -1 if rm - R_IN > R_OUT - rm else 1  # across the band, where there is room
                    pts.append(polar(am + rnd.uniform(-0.03, 0.03) / rm, rm + side * rnd.uniform(0.086, 0.1)))
                    lines.append((m, len(pts) - 1))
            ok, idx = True, []
            for q in pts:
                if not (R_IN - 0.005 <= math.hypot(*q) <= R_OUT + 0.005):
                    ok = False; break
                if not ok_star(rg, S, q, [aged(rg, j, a, q) for a in range(3)], fig, life, others):
                    ok = False; break
                idx.append(add(q, fig))
            if ok:
                for a, b in lines:
                    if not ok_line(rg, S, idx[a], idx[b], life, others):
                        ok = False; break
                    S['lines'].append((idx[a], idx[b]))
            if ok:
                S['shapes'].append(shape or 'bow')
                break
            drop(base)
        else:
            return None
    return S


# Small letter figures for the centre: x along the circle, y outward; one unit = the arm.
LETTERS = {
    'X': lambda a: ([(0, 0), (math.cos(a), math.sin(a)), (-math.cos(a), -math.sin(a)), (math.cos(a), -math.sin(a)), (-math.cos(a), math.sin(a))],
                    [(0, 1), (0, 2), (0, 3), (0, 4)]),
    'Y': lambda a: ([(-1.15, 0), (0, 0), (math.cos(a), math.sin(a)), (math.cos(a), -math.sin(a))],
                    [(0, 1), (1, 2), (1, 3)]),
    'Y5': lambda a: ([(-2.2, 0), (-1.1, 0), (0, 0), (math.cos(a), math.sin(a)), (math.cos(a), -math.sin(a))],
                     [(0, 1), (1, 2), (2, 3), (2, 4)]),
    'U': lambda a: ([(-0.9, 1.0), (-0.9, 0), (0, -0.35), (0.9, 0), (0.9, 1.0)],
                    [(0, 1), (1, 2), (2, 3), (3, 4)]),
    'V': lambda a: ([(-1.0, 0.9), (0, 0), (1.0, 0.9), (2.0, 1.4)], [(0, 1), (1, 2), (2, 3)]),
    'L': lambda a: ([(0, 1.9), (0, 0.95), (0, 0), (1.05, 0)], [(0, 1), (1, 2), (2, 3)]),
    'T': lambda a: ([(-1.0, 0), (0, 0), (1.0, 0), (0, -1.0), (0.2, -2.0)], [(0, 1), (1, 2), (1, 3), (3, 4)]),
    'N': lambda a: ([(-1.2, -0.5), (-0.4, 0.5), (0.4, -0.5), (1.2, 0.5)], [(0, 1), (1, 2), (2, 3)]),
    'tri': lambda a: ([(0, 0.85), (-0.95, -0.4), (0.95, -0.4), (1.9, 0.2)], [(0, 1), (1, 2), (2, 0), (2, 3)]),
}
def _curl(turns, n, grow):
    """n stars along a curl (a spiral when grow > 0), one unit between neighbours."""
    pts, ang, r = [], 0.0, 1.0
    for k in range(n):
        pts.append((r * math.cos(ang), r * math.sin(ang)))
        step = 1.0 / r  # about one unit along the curve
        ang += step * turns
        r += grow
    return pts


LETTERS['C'] = lambda a: (_curl(1.0, 5, 0.0), [(k, k + 1) for k in range(4)])
LETTERS['spiral'] = lambda a: (_curl(1.0, 6, 0.32), [(k, k + 1) for k in range(5)])
LETTERS['hook'] = lambda a: ([(-2.0, 0), (-1.0, 0)] + [(x, y) for x, y in _curl(1.0, 3, 0.0)], [(0, 1), (1, 2), (2, 3), (3, 4)])
LETTERS['UU'] = lambda a: ([(-1.8, 1.4), (-1.8, 0.2), (-0.9, -0.6), (0.9, -0.6), (1.8, 0.2), (1.8, 1.4),
                           (-0.7, 1.6), (-0.7, 0.6), (0, 0.15), (0.7, 0.6), (0.7, 1.6)],
                          [(0, 1), (1, 2), (2, 3), (3, 4), (4, 5), (6, 7), (7, 8), (8, 9), (9, 10)])
LETTERS['S'] = lambda a: ([(k * 0.95 - 2.4, 0.75 * math.sin(k * math.pi / 2)) for k in range(6)], [(k, k + 1) for k in range(5)])
LETTERS['S7'] = lambda a: ([(k * 0.9 - 2.7, 0.8 * math.sin(k * math.pi / 2.5)) for k in range(7)], [(k, k + 1) for k in range(6)])
LETTERS['FF'] = lambda a: ([(-2, 0), (0, 0), (2, 0), (-2, 1.6), (0, 1.6), (2, 1.6),
                           (-1, 2.5), (1, 2.5), (-1, 0.85), (1, 0.85)],
                          [(0, 1), (1, 2), (0, 3), (1, 4), (2, 5), (6, 7), (6, 8), (7, 9)])  # two forks stuck into each other
_snake = [(k * 0.95 - 2.4, 0.75 * math.sin(k * math.pi / 2)) for k in range(6)]
LETTERS['SS'] = lambda a: (_snake + [(x + 0.95, y + 1.7) for x, y in _snake],
                          [(k, k + 1) for k in range(5)] + [(k, k + 1) for k in range(6, 11)])  # two snakes creeping into each other
def _arc(radius, start, end, n):
    return [(radius * math.cos(math.radians(start + (end - start) * k / (n - 1))),
             radius * math.sin(math.radians(start + (end - start) * k / (n - 1)))) for k in range(n)]


LETTERS['CCn'] = lambda a: (_arc(2.1, -60, 240, 7) + _arc(1.0, -20, 200, 5),
                           [(k, k + 1) for k in range(6)] + [(k, k + 1) for k in range(7, 11)])
INNER = {'UU': 6, 'FF': 6, 'SS': 6, 'CCn': 7}
PAIRS = ['UU', 'SS', 'CCn', 'UU', 'SS', 'CCn', 'FF', 'C', 'spiral', 'hook']  # outer regions: curled into each other  # from this star on, the second figure of the pair
SHAPES = ['X', 'Y', 'Y5', 'U', 'V', 'L', 'T', 'N', 'tri', 'C', 'spiral', 'hook', 'UU', 'UU', 'S', 'S7', 'SS', 'CCn', 'CCn']


LETTER_BAND = (0.24, C + 0.05)  # the centre's large figures: its outer ring (the inner part holds the shrunk ones)


def make_letter_set(rg, seed, others, j, nfig=3, start=None, nmin=None, small=False):
    """Small figures of different shapes (X, Y, U, V, L, T, a zigzag, a triangle) in the
    centre's band by the circle; start: a set to add them to (the starter's birth sign)."""
    rnd = random.Random(seed)
    life = [p for p, _, _ in LIFE_PLACES[REG[rg]['disc']]]
    S = start or {'kind': 'slot', 'j': j, 'stars': [], 'lines': [], 'fig': [], 'ages': [[], [], []], 'shapes': []}
    S.setdefault('shapes', [])
    first = max(S['fig']) + 1 if S['fig'] else 0
    pool = SHAPES if (inner(rg) or small) else PAIRS
    order = rnd.sample(pool, len(pool))  # a different shape for each figure
    need = nfig if nmin is None else nmin

    def add(q, fig):
        S['stars'].append(q)
        S['fig'].append(fig)
        for a in range(3):
            S['ages'][a].append(aged(rg, j, a, q))
        return len(S['stars']) - 1

    def drop(n):
        while len(S['stars']) > n:
            S['stars'].pop(); S['fig'].pop()
            for a in range(3):
                S['ages'][a].pop()
        S['lines'] = [(x, y) for x, y in S['lines'] if x < n and y < n]

    theta0 = S.get('free_from', rnd.uniform(0, 2 * math.pi))
    bump = 0
    for fig0 in range(first, first + nfig):
        fig = fig0 + bump
        optional = fig0 - first >= need
        room = room_of(S, others)
        for attempt in range(120 if optional else 400):
            base = len(S['stars'])
            shape = order[(fig0 - first + attempt // 40) % len(order)]  # the next shape if this one won't fit
            arm = rnd.uniform(0.088, 0.11) if inner(rg) else rnd.uniform(0.095, 0.115)
            pts, lines = LETTERS[shape](math.radians(rnd.uniform(28, 40)))
            turn = math.radians(rnd.uniform(-22, 22)) + math.pi / 2 * rnd.randrange(4)
            if not inner(rg):
                turn = rnd.uniform(0, 2 * math.pi)
            c, s_ = math.cos(turn), math.sin(turn)
            local = [((x * c - y * s_) * arm, (x * s_ + y * c) * arm) for x, y in pts]
            ys = [y for _, y in local]
            if not inner(rg):  # an outer region: its middle at the most open place, where all of it fits
                mx, my = sum(x for x, _ in local) / len(local), sum(ys) / len(ys)
                cands = sorted((random_point(rg, rnd, j) for _ in range(80)), key=lambda q: -room(q))
                world = None
                for cq in cands[:6]:
                    w = [(cq[0] + x - mx, cq[1] + y - my) for x, y in local]
                    if all(in_slot(rg, q, j) for q in w):
                        world = w
                        break
                if world is None:
                    continue
            if inner(rg):
                lo, hi = LETTER_BAND[0] - min(ys), LETTER_BAND[1] - max(ys)
                if lo > hi:
                    continue
                spots = []  # the most open places for its middle
                for _ in range(24):
                    rc_, ang_ = rnd.uniform(lo, hi), rnd.uniform(0, 2 * math.pi)
                    spots.append((room(polar(ang_, rc_ + sum(ys) / len(ys))), rc_, ang_))
                spots.sort(reverse=True)
                _, rc, ang = rnd.choice(spots[:3])
                world = [polar(ang + x / rc, rc + y) for x, y in local]
            ok, idx = True, []
            for q in world:
                if not ok_star(rg, S, q, [aged(rg, j, a, q) for a in range(3)], fig, life, others):
                    ok = False; break
                idx.append(add(q, fig))
            if ok:
                for a, b in lines:
                    if not ok_line(rg, S, idx[a], idx[b], life, others):
                        ok = False; break
                    S['lines'].append((idx[a], idx[b]))
            if ok:
                S['shapes'].append(shape)
                if shape in INNER:
                    for k in idx[INNER[shape]:]:
                        S['fig'][k] = fig + 1
                    S['shapes'].append(shape + ' inner')
                    bump += 1
                break
            drop(base)
        else:
            if optional:
                break
            return None
    return S


def birth_sign_start(rg, today=None):
    """Today's birth sign of the centre, its shape kept, as large as fits in the outer ring
    (LETTER_BAND): turned and placed so every star lies in it."""
    f = next(f for f in FIGS if f['region'] == rg and f['sign'])
    P = f['stars']
    cx, cy = sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P)
    lo, hi = LETTER_BAND
    best = None
    for s10 in range(100, 30, -2):
        scale = s10 / 100
        for turn_deg in range(0, 360, 6):
            c, s_ = math.cos(math.radians(turn_deg)), math.sin(math.radians(turn_deg))
            local = [(((p[0] - cx) * c - (p[1] - cy) * s_) * scale, ((p[0] - cx) * s_ + (p[1] - cy) * c) * scale) for p in P]
            for r100 in range(int(hi * 1000), int(lo * 1000), -5):  # as near the edge as it fits
                R = r100 / 1000
                pts = [(x, y - R) for x, y in local]  # its middle R above the centre
                rs = [math.hypot(*q) for q in pts]
                if min(rs) >= lo and max(rs) <= hi:
                    best = (scale, pts)
                    break
            if best:
                break
        if best:
            break
    scale, R = best

    def placed(deg):
        ca, sa = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        return [(x * ca - y * sa, x * sa + y * ca) for x, y in R]
    # round its ring to where it keeps furthest from the outer regions' stars and lines (all ages)
    stars_, segs_ = [], []
    for r_, sets in (today or {}).items():
        for S_ in sets:
            for a in range(3):
                Q = positions(r_, S_, a)
                stars_ += Q
                segs_ += [(Q[x], Q[y]) for x, y in S_['lines']]

    def clearance(d):
        pts = placed(d)
        c = min((dist(q, s) - NB_STAR for q in pts for s in stars_), default=9)
        return min(c, min((seg_dist(q, a, b) - NB_LINE for q in pts for a, b in segs_), default=9))
    deg = max(range(0, 360, 2), key=clearance)
    R = placed(deg)
    S = {'kind': 'slot', 'j': 0, 'stars': [], 'lines': [], 'fig': [], 'ages': [[], [], []], 'shapes': ['sign'], 'scale': scale}
    for q in R:
        S['stars'].append(q); S['fig'].append(0)
        for a in range(3):
            S['ages'][a].append(aged(rg, 0, a, q))
    S['lines'] = [tuple(l) for l in f['lines']]
    return S


def meets_cyclic(rg, made, j):
    """Per age of set j: every made set of rg at the age it has when j has that age (the cycle)."""
    out = []
    for a in range(3):
        P, segs = [], []
        for k, S in made.items():
            for b in range(3):
                if k != j and (j + a - k - b) % CYCLE == 0:
                    Q = positions(rg, S, b)
                    P += Q
                    segs += [(Q[x], Q[y]) for x, y in S['lines']]
        out.append((P, segs))
    return out


def meets_linear(rg, made, j):
    """Per age of set j: the older sets of rg at the age they have then."""
    out = []
    for a in range(3):
        P, segs = [], []
        for k, S in made.items():
            b = a + (j - k)
            if k < j and b <= 2:
                Q = positions(rg, S, b)
                P += Q
                segs += [(Q[x], Q[y]) for x, y in S['lines']]
        out.append((P, segs))
    return out


def disc_run(disc):
    global EDGE_HI, REACH
    regions = [rg for rg in REG if REG[rg]['disc'] == disc]
    centre = next(rg for rg in regions if inner(rg))
    outers = [rg for rg in regions if rg != centre]
    made = {rg: {} for rg in regions}
    log = []
    lists = lambda: {r: list(m.values()) for r, m in made.items()}
    # 1. the centre's starter: at least as many stars per figure as today's (stories keep star numbers)
    counts = [len(f['stars']) for f in FIGS if f['region'] == centre]
    today = {rg: [set0(rg)] for rg in outers}
    nP, nS = near_region(centre, *neighbours(centre, today))
    for k in range(300):
        S = make_letter_set(centre, 500000 + 1000 * disc + k, [(nP, nS)] * 3, 0, nfig=4, nmin=2, start=birth_sign_start(centre))
        if S:
            break
    else:
        return disc, None, [f'{centre}: starter STUCK']
    sign = next(f['birthsign'] for f in SKY['figures'] if f['region'] == centre and f.get('birthsign'))
    S['labels'] = [('sign', sign)] + [None] * max(S['fig'])
    made[centre][0] = S
    log.append(f'{centre}: starter seed {500000 + 1000 * disc + k}, shapes {S["shapes"]}, stars per figure {[S["fig"].count(x) for x in range(3)]}')
    print(log[-1], flush=True)
    # 2. today's outer figures, nudged once (today's rules kept), round the starter
    for rg in outers:
        S0 = relax_set0(rg, {o: made[o][0] for o in regions if 0 in made[o]})
        made[rg][0] = S0
        m = S0['moved']
        log.append(f"{rg}: today's set nudged, {len(m)} stars moved, most {m[0][0] if m else 0:.3f}, left {S0['left']:.4f}")
        print(log[-1], flush=True)
    # 3. new sets
    for j in range(1, CYCLE):
        for ri, rg in enumerate([centre] + outers):
            nP, nS = near_region(rg, *neighbours(rg, lists()))
            own = meets_cyclic(rg, made[rg], j) if rg == centre else meets_linear(rg, made[rg], j)
            others = [(P + nP, segs + nS) for P, segs in own]
            if rg == centre:
                tries = [((5, 3), None, None, s) for s in range(300)] + [((4, 2), None, None, s) for s in range(300, 700)]
            else:
                tries = [((4, 2), 0.24, 0.6, s) for s in range(40)] + [((3, 1), 0.24, 0.6, s) for s in range(40, 80)] \
                    + [((3, 1), 0.18, 0.4, s) for s in range(80, 160)]
            for (nfig, nmin), edge, reach, k in tries:
                seed = 100000 * disc + 1000 * ri + 50 * j + k
                if rg == centre:
                    S = make_letter_set(rg, seed, others, j, nfig=nfig, nmin=nmin)
                else:
                    EDGE_HI, REACH = edge, reach
                    S = make_set(rg, seed, nfig, others, j, nmin=nmin)
                if S:
                    made[rg][j] = S
                    what = f'shapes {S["shapes"]}' if rg == centre else f'{max(S["fig"]) + 1} figure(s), lines up to {edge}'
                    log.append(f'{rg}: set {j} seed {seed}, {what}, {len(S["stars"])} stars')
                    print(log[-1], flush=True)
                    break
            else:
                log.append(f'{rg}: set {j} STUCK')
                print(log[-1], flush=True)
                return disc, {rg: [m[k] for k in sorted(m)] for rg, m in made.items()}, log
    return disc, {rg: [m[k] for k in range(CYCLE)] for rg, m in made.items()}, log


def meets_grow(rg, made, j):
    """Per age of set j: every made set of rg at the age it has at the same level
    (set k at age a shows at level k - a)."""
    out = []
    for a in range(3):
        P, segs = [], []
        for k, S in made.items():
            for b in range(3):
                if k != j and (j - a - k + b) % CYCLE == 0:
                    Q = positions(rg, S, b)
                    P += Q
                    segs += [(Q[x], Q[y]) for x, y in S['lines']]
        out.append((P, segs))
    return out


def disc_run_grow(disc, rounds=8):
    global EDGE_HI, REACH
    regions = [rg for rg in REG if REG[rg]['disc'] == disc]
    centre = next(rg for rg in regions if inner(rg))
    outers = [rg for rg in regions if rg != centre]
    made = {rg: {} for rg in regions}
    log = []
    lists = lambda: {r: list(m.values()) for r, m in made.items()}

    def say(line):
        log.append(line)
        print(line, flush=True)

    # set 0: the centre's birth sign and two small figures; today's outer figures, nudged once
    today = {rg: [set0(rg)] for rg in outers}
    nP, nS = near_region(centre, *neighbours(centre, today))
    for k in range(400):
        S = make_letter_set(centre, 500000 + 1000 * disc + k, [([], [], nP, nS)] * 3, 0, nfig=3, nmin=1,
                            start=birth_sign_start(centre, today))
        if S:
            break
    else:
        return disc, None, [f'{centre}: starter STUCK']
    S['labels'] = [('sign', next(f['birthsign'] for f in SKY['figures'] if f['region'] == centre and f.get('birthsign')))]
    made[centre][0] = S
    for rg in outers:
        S0 = relax_set0(rg, {o: made[o][0] for o in regions if 0 in made[o]})
        figs = [f for f in SKY['figures'] if f['region'] == rg]
        made[rg][0] = {'kind': 'slot', 'j': 0, 'stars': list(S0['stars']), 'lines': list(S0['lines']), 'fig': list(S0['fig']),
                       'ages': [[aged(rg, 0, a, q) for q in S0['stars']] for a in range(3)],
                       'labels': [(('sign', f['birthsign']) if f.get('birthsign') else ('name', f['name'])) for f in figs]}
        say(f"{rg}: today's set nudged, {len(S0['moved'])} stars moved, left {S0['left']:.4f}")

    def others_for(rg, j):
        nP, nS = near_region(rg, *neighbours(rg, lists()))
        return [(P, segs, nP, nS) for P, segs in meets_grow(rg, made[rg], j)]

    # 1. every new set its basic figures: two, or one where two won't fit
    for j in (1, 2, 3, 4):
        for ri, rg in enumerate([centre] + outers):
            others = others_for(rg, j)
            if rg == centre:
                tries = [('shape', 3, s) for s in range(300)] + [('shape', 2, s) for s in range(300, 600)] + [('shape', 1, s) for s in range(600, 800)]
            else:
                tries = [('shape', 2, s) for s in range(80)] + [('shape', 1, s) for s in range(80, 160)] + [('free', 1, s) for s in range(160, 240)]
            for kind, nfig, k in tries:
                seed = 100000 * disc + 1000 * ri + 50 * j + k
                if kind == 'shape':
                    S = make_letter_set(rg, seed, others, j, nfig=nfig)
                else:
                    EDGE_HI, REACH = 0.2, 0.32
                    S = make_set(rg, seed, nfig, others, j)
                if S:
                    made[rg][j] = S
                    break
            else:
                say(f'{rg}: set {j} STUCK')
                return disc, {rg: [m[k] for k in sorted(m)] for rg, m in made.items()}, log
    # 2. then the sets take turns: one more figure each, round after round, while they fit
    for rnd_ in range(rounds):
        added = 0
        for j in range(CYCLE):
            for ri, rg in enumerate([centre] + outers):
                S = made[rg][j]
                before = max(S['fig']) + 1
                seed = 700000 + 100000 * disc + 10000 * rnd_ + 1000 * ri + 10 * j
                if rg == centre or (rnd_ + j + ri) % 3:  # mostly shapes curled into each other
                    make_letter_set(rg, seed, others_for(rg, j), j, nfig=1, nmin=0, start=S)
                    if rg == centre:  # the centre: a second try each round
                        make_letter_set(rg, seed + 7, others_for(rg, j), j, nfig=1, nmin=0, start=S)
                else:  # now and then a short free figure
                    EDGE_HI, REACH = 0.2, 0.32
                    make_set(rg, seed, 1, others_for(rg, j), j, nmin=0, start=S)
                added += max(S['fig']) + 1 - before
        say(f'disc {disc}, round {rnd_ + 1}: {added} figures added')
        if not added:
            break
    extra = 0
    for j in (1, 2, 3):  # large at openings 4 and 3 (1, 2), middle at 3 (3)
        for ri, rg in enumerate([centre] + outers):
            S = made[rg][j]
            for k in range(6):
                before = max(S['fig']) + 1
                seed = 800000 + 100000 * disc + 1000 * ri + 50 * j + k
                if k % 2 or rg == centre:
                    make_letter_set(rg, seed, others_for(rg, j), j, nfig=1, nmin=0, start=S, small=True)
                else:
                    EDGE_HI, REACH = 0.18, 0.28
                    make_set(rg, seed, 1, others_for(rg, j), j, nmin=0, start=S)
                extra += max(S['fig']) + 1 - before
    say(f'disc {disc}, last pass for openings 3 and 4: {extra} figures added')
    for rg in regions:
        for j, S in made[rg].items():
            if 'labels' in S:
                S['labels'] += [None] * (max(S['fig']) + 1 - len(S['labels']))
        say(f"{rg}: figures per set {[max(made[rg][j]['fig']) + 1 for j in range(CYCLE)]}, stars {[len(made[rg][j]['stars']) for j in range(CYCLE)]}")
    return disc, {rg: [m[k] for k in range(CYCLE)] for rg, m in made.items()}, log


def state_sets_grow(rg, n, designs):
    return [(designs[(n + age) % CYCLE], age) for age in range(3)]


def state_sets10(rg, n, designs):
    if inner(rg):
        return [(designs[(n - age) % CYCLE], age) for age in range(3)]
    return [(designs[n - age], age) for age in range(3) if 0 <= n - age < len(designs)]


def region_sets(args):
    ri, rg, count, first = args
    sets = [first]
    seed = 1000 * ri
    log = []
    while len(sets) < count and seed < 1000 * ri + 60:
        seed += 1
        S = make_set(rg, seed, 1 if inner(rg) and len(sets) <= 2 else 2, meets(rg, sets), len(sets))
        if S is None:
            log.append(f'{rg}: set {len(sets)} seed {seed} stuck')
            continue
        sets.append(S)
        log.append(f'{rg}: set {len(sets) - 1} seed {seed}, {len(S["stars"])} stars')
    return rg, sets, log


if __name__ == '__main__':
    import pickle
    from multiprocessing import Pool
    out = Path(sys.argv[1])
    with Pool(2) as pool:
        results = pool.map(disc_run_grow, (0, 1))
    designs = {}
    for disc, sets, log in results:
        if sets is None:
            print('\n'.join(log)); sys.exit(1)
        designs.update(sets)
    state_sets = state_sets_grow
    if all(len(v) == CYCLE for v in designs.values()):
        for disc in (0, 1):
            for n in range(CYCLE):
                print('disc', disc, 'level', n, check_state(disc, n, designs), flush=True)
    (out / 'designs16.pkl').write_bytes(pickle.dumps(designs))
