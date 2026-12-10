"""Your Legend: a character's reputation values (see "Your Legend" on
app/create/tools and the tutorial section in app/create/tutorial).

Stored on the character doc as `legend: {name: 0-100}` (floats), one entry per name;
stories reach them per character ($lead.mercy in a story = legend.mercy on
the lead). The names come in pairs, and every pair (fame/infamy too, since
2026-12-09) is one scale, so only one side of it is ever above 0.

A change is applied to the character the moment it happens (change_legend,
the one write path, through apply_change, the one calculation). Some
values fade with time (Renown, "out of sight, out of mind"; once it is 0,
Obscurity grows instead): the fade is worked out on read from
legendUpdatedAt (decayed), like attribute healing, and folded in on the
next write. Every adventure started adds Renown to each member, up to a
cap (ADVENTURE_START, adventures.start_adventure), and its end adds Courage
to a hero who stood or Cowardice to one who ran (RUN_STOOD, RUN_AWAY,
adventures._run_legend); a free story gives each only once per hero.
Stories change it too:
a story's `<<set $lead.mercy += 3>>` goes straight into the character doc,
with the rules from data/legend-rules.json applied (apply_change). Stories
can't farm it (planned, ARCHITECTURE.md "Legend and story points"): a
story changes at most 2 pairs (echoes don't count), and its changes per
character come from points set aside at the first run, at most 10 per pair.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from backend.db import get_database

# (first, second) per pair - the same order as the tools page table.
LEGEND_PAIRS = (
    ("fame", "infamy"),
    ("renown", "obscurity"),
    ("faith", "heresy"),
    ("honor", "shame"),
    ("loyalty", "treachery"),
    ("mercy", "cruelty"),
    ("courage", "cowardice"),
    ("favour", "disgrace"),
    ("purity", "corruption"),
    ("wildkin", "despoiler"),
)

LEGEND_KEYS = tuple(name for pair in LEGEND_PAIRS for name in pair)

# Story variable prefix: $meta_<key> in a story maps to legend.<key>.
STORY_PREFIX = "meta_"

RULES = json.loads((Path(__file__).parent / "data" / "legend-rules.json").read_text())
MAX = RULES["max"]

# name -> the other name of its pair
_PARTNER = {a: b for a, b in LEGEND_PAIRS} | {b: a for a, b in LEGEND_PAIRS}
# (from, cost) per growth step, lowest first: what a point costs away from 0 from that height on
_GROWTH = sorted((float(step["from"]), float(step["cost"])) for step in RULES["growth"]["steps"])
_ECHOES: dict = {}
for _link in RULES["echoes"]["links"]:
    _ECHOES.setdefault(_link["from"], []).append(_link["to"])


def default_legend() -> dict:
    """A new character's legend: every value 0."""
    return {key: 0.0 for key in LEGEND_KEYS}


def with_defaults(legend) -> dict:
    """A stored legend with every known name present (0 when missing), for
    characters created before the legend existed or before a name was added."""
    out = default_legend()
    for key, value in (legend or {}).items():
        if key in out:
            out[key] = float(value)
    return out


# Stored values are floats: a quarter or half of a small change (an echo of
# +1 is 0.25) must not be lost to rounding. Kept to a few decimals so float
# noise (0.1 + 0.2) never piles up; levels use the whole part.
DECIMALS = 4


def _clamp(value: float, low: float, high: float) -> float:
    return round(max(low, min(high, value)), DECIMALS)


def _move(position: float, raw: float) -> float:
    """A pair's scale (-MAX..MAX, positive toward the changed name) moved by
    `raw`: back toward 0 in full, then away from 0 at the growth costs
    (a point costs more the higher it already is), never past MAX."""
    if raw == 0:
        return position
    sign = 1.0 if raw > 0 else -1.0
    raw = abs(raw)
    if position * sign < 0:
        back = min(raw, abs(position))
        position += sign * back
        raw -= back
        if raw <= 0:
            return position
    height = abs(position)
    while raw > 1e-9 and height < MAX:
        cost, top = 1.0, MAX
        for i, (start, step_cost) in enumerate(_GROWTH):
            if height >= start:
                cost = step_cost
                top = _GROWTH[i + 1][0] if i + 1 < len(_GROWTH) else MAX
        gained = min(top - height, raw / cost)
        height += gained
        raw -= gained * cost
    return sign * min(height, MAX)


def _apply_one(legend: dict, name: str, amount: float) -> None:
    """One change on its own pair, in place: the pair moves as one number
    (raising one side first wears the other down to 0, in full), and away
    from 0 it grows slower the higher it is (_move)."""
    partner = _PARTNER[name]
    scale = _clamp(_move(legend[name] - legend[partner], amount), -MAX, MAX)
    legend[name] = max(scale, 0.0)
    legend[partner] = max(-scale, 0.0)


def apply_change(legend, name: str, amount: float, cap=None) -> dict:
    """The legend after one change: `<<set $lead.<name> += amount>>`
    (a negative amount is `-=`). Every change - stories, foraging, anything
    later - goes through here, so the related values always move with it.

    Returns a new dict; the input is not changed. Rules (legend-rules.json):
      - the two sides of a pair are one scale (fame/infamy too);
      - away from 0 a point costs more the higher it is (growth: 1 raw point
        below 50, 2 from 50, 3 from 70, 4 from 90); back toward 0 is full;
      - a rise echoes its share (a quarter) into linked names, through the
        same pair rules, and an echo never echoes again;
      - every value stays within 0-100;
      - with a cap (the platform's own sources, e.g. setting out), a rise
        never takes `name` past it: from the cap or above it does nothing,
        below it stops there.
    """
    if name not in _PARTNER:
        raise ValueError(f"unknown legend name {name!r}")
    amount = float(amount)
    out = with_defaults(legend)
    if cap is not None and amount > 0 and out[name] >= cap:
        return out
    _apply_one(out, name, amount)
    if cap is not None and amount > 0 and out[name] > cap:
        out[name] = float(cap)  # its partner is 0 while it is above 0
    if amount > 0:
        echo = amount * RULES["echoes"]["share"]
        for target in _ECHOES.get(name, []):
            _apply_one(out, target, echo)
    return out


def apply_changes(legend, changes) -> dict:
    """Several changes in order, e.g. [("mercy", 3), ("courage", -1)]; a
    change may carry a cap as its third part, ("renown", 1, 25)."""
    out = with_defaults(legend)
    for name, amount, *cap in changes:
        out = apply_change(out, name, amount, cap[0] if cap else None)
    return out


def _parse_time(value):
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def decayed(legend, updated_at, now=None) -> dict:
    """The legend as it is now: the stored values with what has faded since
    the last write (updated_at, the character's legendUpdatedAt). Computed
    on read, nothing is written. No timestamp (a character stored before the
    fade existed, or never written) means nothing has faded yet.

    A fade moves its pair's scale like a change (_apply_one, no echoes):
    Renown falls in full, and once it is 0 Obscurity grows, at the growth
    costs. Always the same way, so working it out in one go or folded in at
    any write in between comes to the same."""
    out = with_defaults(legend)
    since = _parse_time(updated_at)
    if since is None:
        return out
    days = ((now or datetime.now(timezone.utc)) - since).total_seconds() / 86400
    if days <= 0:
        return out
    for rule in RULES["decay"]["names"]:
        _apply_one(out, rule["name"], -days * rule["points"] / rule["days"])
    return out


# What setting out on an adventure does to each member (legend-rules.json
# "adventure"), up to its cap: the platform's, never part of a story's Legend points.
ADVENTURE_START = (
    (RULES["adventure"]["name"], float(RULES["adventure"]["perStart"]), float(RULES["adventure"]["cap"])),
)
# How a run ended (legend-rules.json "runs"): standing to the end, running away.
RUN_STOOD = ((RULES["runs"]["stood"], float(RULES["runs"]["points"])),)
RUN_AWAY = ((RULES["runs"]["ran"], float(RULES["runs"]["points"])),)


def level(value: float) -> str:
    """The level name of a value (the whole part counts)."""
    for low, name in ((90, "legendary"), (70, "storied"), (50, "heralded"), (30, "known"), (10, "whispered")):
        if value >= low:
            return name
    return "none"


async def change_legend(address: str, character_id: str, changes):
    """Apply changes (list of (name, amount)) to a character's stored legend
    in one write, and return the new legend (None if there is no such
    character). The one way a legend is written.

    Read, compute, then write only if nobody else wrote in between
    (legendSeq), retrying a few times, so two changes at once never lose one.
    The write is checked through update_one's modified count: on this
    database (Firestore, MongoDB compatible) find_one_and_update can report a
    match to several callers at once although only one write lands.
    """
    db = get_database()
    for _ in range(8):
        doc = await db.characters.find_one(
            {"address": address, "id": character_id},
            {"legend": 1, "legendSeq": 1, "legendUpdatedAt": 1},
        )
        if doc is None:
            return None
        # Fold in what has faded so far, then restart the fade clock at now,
        # so nothing fades twice.
        now = datetime.now(timezone.utc)
        current = decayed(doc.get("legend"), doc.get("legendUpdatedAt"), now)
        new = apply_changes(current, changes)
        seq = doc.get("legendSeq")
        result = await db.characters.update_one(
            {"address": address, "id": character_id, "legendSeq": seq},
            {"$set": {"legend": new, "legendUpdatedAt": now.isoformat()}, "$inc": {"legendSeq": 1}},
        )
        if result.modified_count == 1:
            return new
    raise RuntimeError(f"legend of {character_id} kept changing, gave up")
