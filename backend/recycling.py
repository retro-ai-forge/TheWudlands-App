"""
Item recycling: breaking a crafted item back down into a fraction of the raw
materials its recipe's full chain would need, rather than refunding the
recipe outright.

Yield formula (per raw material family, capped at 91% until a future magic
bonus can push past that): 25% base + the character's profession level
(1-30) in whichever profession works that raw family (see
resources_catalog.PROFESSION_RAW_FAMILIES) as a flat percent, 0 with no matching
profession + a station-tool bonus (0/5/10/15/20/25/30% for
none/T1/.../T6) from the BEST-tier crafting station that works that raw
family (data/salvage-yields.json "stations") and stands where the salvage
happens, at home or at camp: a sword gets its ore's share from the anvil,
its wood's from the workbench. Stations are condition-tracked items
(needsItemDefinition); one carried in a bag or worn doesn't count, nor one
in the shared vault - see _best_station_tool_tier. Plus a worn
hunters_charm's tier as a flat 1-6% (0 unworn). 25 + 30 + 30 + 6 = 91, matching the design note this
module implements.

The recovered amount is never handed back as raw units alone: it's
converted into the highest-tier processed intermediates the recipe's own
chain would make from that much raw material, greedily (as many of the
biggest processed unit as fit, then the next tier down on the remainder,
down to whatever raw units are left over) - see resolve_salvage_preview.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from backend import item_condition, items_catalog
from backend.resources_catalog import PROFESSION_RAW_FAMILIES

_DATA_DIR = Path(__file__).resolve().parent / "data"
_RECIPES_PATH = _DATA_DIR / "craft-recipes.json"


def _load_recipes() -> dict[str, dict]:
    data = json.loads(_RECIPES_PATH.read_text())
    return {row["familyId"]: row for row in data}


_RECIPES_BY_FAMILY: dict[str, dict] = _load_recipes()


def has_recipe(family_id: str) -> bool:
    return family_id in _RECIPES_BY_FAMILY


_SALVAGE_DATA: dict = json.loads((_DATA_DIR / "salvage-yields.json").read_text())


def _load_salvage_yields() -> dict[str, dict[str, int]]:
    data = _SALVAGE_DATA
    chips = [family_id for family_id in items_catalog.ITEM_FAMILIES_BY_ID if family_id.startswith("chip_")]
    return {**data["yields"], **{family_id: data["blueprintChip"] for family_id in chips}}


# Fixed yields for families without a recipe (data/salvage-yields.json): raw family ->
# units per unit salvaged, of the salvaged thing's own tier (raw clockwork into ore).
# Blueprint chips share one yield, whatever their station.
SALVAGE_YIELDS: dict[str, dict[str, int]] = _load_salvage_yields()


def is_salvageable(family_id: str) -> bool:
    """Has a fixed yield of its own, or a recipe to walk back - but never a raw
    material made by a recipe (sand ground from stone): it would only turn back."""
    if family_id in SALVAGE_YIELDS:
        return True
    family = items_catalog.ITEM_FAMILIES_BY_ID.get(family_id)
    return family_id in _RECIPES_BY_FAMILY and not (family and "raw_resource" in family.kind)


# Both raw and processed id lookups now go through the unified catalog.
# FINAL_ITEM_ROWS_BY_FAMILY_TIER maps (family_id, tier) -> {"id": ...,
# "name": ..., ...} for every tiered catalog row (raw, processed, tools,
# etc.). The old separate _RAW / _PROCESSED dicts are no longer needed
# because _concrete_id_and_name now reads from that single dict directly.

# Processed families that represent a raw material being consumed as
# fuel/reagent rather than staying physically present in whatever gets
# crafted from them - firewood (5 wood, split with an axe, then burned as fuel
# in metal_ingot, metal_bar, ink and the smokehouse's food; it took coal's
# place on 2026-12-30) is the one confirmed case today. Any raw material
# reached ONLY through a family in this set is dropped entirely from
# recycling - never shown, never recovered. Extend this set as more fuel/
# reagent-only intermediates are identified.
NON_RECOVERABLE_PROCESSED_FAMILIES: frozenset[str] = frozenset({"firewood"})

# Flat percentage-point penalty subtracted from the yield total by an
# item's condition (backend.item_condition: new / used / damaged / broken,
# data/item-conditions.json "salvagePenalty") - shown in the salvage popup
# (SALVAGE_CONDITION_PENALTY in app/.../inventory/ChopBlockPopup.tsx). Result is floored at 0.
CONDITION_PENALTY = item_condition.SALVAGE_PENALTY
SALVAGE_MINIMUM = item_condition.SALVAGE_MINIMUM


SALVAGE_BASE_PERCENT = 25
STATION_TOOL_PERCENT_PER_TIER = 5  # T1=5% ... T6=30%
CHARM_PERCENT_PER_TIER = 1  # T1=1% ... T6=6%
CHARM_FAMILY_ID = "hunters_charm"
# 25 (base) + 30 (T6 station tool) + 30 (level-30 profession) + 6 (T6 charm).
MAX_YIELD_PERCENT = 91


# raw family -> the crafting stations that raise its share (data/salvage-yields.json
# "stations"). A station is a base-tools.json family, a condition-tracked item instance.
SALVAGE_STATIONS: dict[str, list[str]] = _SALVAGE_DATA["stations"]
# One in a bag, on the cart or in the hands doesn't count.
_STATION_LOCATIONS = ("home", "camp")


def _best_station_tool_tier(character: dict, raw_family_id: str) -> int:
    """
    Highest tier among the crafting stations that work `raw_family_id`
    (SALVAGE_STATIONS) and stand in the home or camp storage the salvage
    happens in (merged into gear.items when read). One carried or worn has to
    be set down there first (decided 2026-12-30). 0 if none.
    """
    stations = SALVAGE_STATIONS[raw_family_id]
    best = 0
    for instance in (character.get("gear", {}).get("items", []) or []):
        if instance.get("familyId") in stations and instance.get("location") in _STATION_LOCATIONS:
            entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(instance.get("itemId"))
            if entry:
                best = max(best, entry.tier)
    return best


def _equipped_charm_tier(character: dict) -> int:
    """Tier of a hunters_charm currently equipped in the Neck slot (0 if
    none worn) - only an equipped instance counts, not one merely owned."""
    best = 0
    for instance in character.get("gear", {}).get("items", []) or []:
        if instance.get("familyId") != CHARM_FAMILY_ID or instance.get("location") != "body":
            continue
        if "Neck" not in (instance.get("slotRef") or []):
            continue
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(instance.get("itemId"))
        if entry:
            best = max(best, entry.tier)
    return best


def _profession_skill_percent(character: dict, raw_family_id: str) -> int:
    """
    Highest level (1-30) among the character's own professions that work
    `raw_family_id` (resources_catalog.PROFESSION_RAW_FAMILIES) - the same
    match _crafting_xp_increments uses to decide which profession slot(s) a
    raw material grants XP to. 0 if no profession slot matches.
    """
    profession = character.get("profession", {})
    best = 0
    for n in (1, 2, 3):
        if raw_family_id in PROFESSION_RAW_FAMILIES.get(profession.get(f"prof{n}") or "", ()):
            best = max(best, profession.get(f"lvl{n}") or 0)
    return best


@dataclass(frozen=True)
class YieldBreakdown:
    """The four components that add up to one raw material's recycling
    yield percent - carried separately so the salvage popup can print each
    contributing line, not just the total."""

    base: int
    skill: int
    tool: int
    charm: int

    @property
    def total(self) -> int:
        return min(self.base + self.skill + self.tool + self.charm, MAX_YIELD_PERCENT)


def resolve_yield(character: dict, raw_family_id: str) -> YieldBreakdown:
    return YieldBreakdown(
        base=SALVAGE_BASE_PERCENT,
        skill=_profession_skill_percent(character, raw_family_id),
        tool=_best_station_tool_tier(character, raw_family_id) * STATION_TOOL_PERCENT_PER_TIER,
        charm=_equipped_charm_tier(character) * CHARM_PERCENT_PER_TIER,
    )


@dataclass(frozen=True)
class RecoveryDenomination:
    """One "coin" recycling can hand back for a raw family - either the
    processed family itself (a unit of which costs `raw_units_per_one` raw
    units to make, per its own recipe's recoverable-only chain) or the raw
    material itself (`raw_units_per_one` == 1)."""

    family_id: str
    category: str  # "raw" | "processed"
    raw_units_per_one: int


@dataclass
class _RecoveryBucket:
    """Running total for one raw family while walking a recipe's chain,
    plus every denomination discovered along the way that's purely built
    from that one raw family (see _accumulate_recovery)."""

    total_units: int = 0
    denominations: Dict[str, RecoveryDenomination] = None

    def __post_init__(self):
        if self.denominations is None:
            self.denominations = {}


def _accumulate_recovery(
    family_id: str, category: str, qty: int, seen: frozenset[str] = frozenset()
) -> Dict[str, _RecoveryBucket]:
    """
    Walks `family_id`'s own recipe chain (`qty` units of it) down through
    every ingredient line, dropping any line that's non-recoverable (see
    NON_RECOVERABLE_PROCESSED_FAMILIES) or unresolvable (a "final"/tool
    ingredient). Unlike a naive single-raw-family walk, this NEVER discards
    a whole node just because it mixes more than one raw family (e.g.
    reinforced_frame = wood + bone, dressed_meat = meat + bone_blade->bone)
    - it always keeps recursing per ingredient line, crediting each raw
    family its own share.

    Returns raw_family_id -> _RecoveryBucket. A node only gets added as a
    denomination of its OWN bucket (via `denominations[family_id]`) when
    its entire recoverable content traces to that single raw family (i.e.
    the result has exactly one bucket) - a mixed node is still walked
    through for its children's totals, it just can't be handed back as one
    unit of itself.
    """
    if category == "raw":
        return {family_id: _RecoveryBucket(qty, {family_id: RecoveryDenomination(family_id, "raw", 1)})}
    if category != "processed" or family_id in NON_RECOVERABLE_PROCESSED_FAMILIES or family_id in seen:
        return {}
    recipe = _RECIPES_BY_FAMILY.get(family_id)
    if recipe is None:
        return {}
    seen = seen | {family_id}

    result: Dict[str, _RecoveryBucket] = {}
    for ing0 in recipe["ingredients"]:
        options = ing0["alternatives"] if "alternatives" in ing0 else [ing0]
        chosen = next((o for o in options if o.get("consumed", True)), None)
        if chosen is None or chosen["category"] not in ("raw", "processed"):
            continue
        child = _accumulate_recovery(chosen["familyId"], chosen["category"], chosen["qty"] * qty, seen)
        for raw_family, child_bucket in child.items():
            bucket = result.setdefault(raw_family, _RecoveryBucket())
            bucket.total_units += child_bucket.total_units
            for fid, denom in child_bucket.denominations.items():
                existing = bucket.denominations.get(fid)
                if existing is None or denom.raw_units_per_one > existing.raw_units_per_one:
                    bucket.denominations[fid] = denom

    if len(result) == 1:
        (bucket,) = result.values()
        raw_units_per_one = bucket.total_units // qty
        bucket.denominations[family_id] = RecoveryDenomination(family_id, "processed", raw_units_per_one)
    return result


@dataclass(frozen=True)
class RecoveredLine:
    """One line of a recovery breakdown, e.g. "1 iron bar" or the leftover
    "2 iron ore"."""

    family_id: str
    concrete_id: str
    name: str
    tier: int
    category: str  # "raw" | "processed"
    qty: int


def _concrete_id_and_name(family_id: str, category: str, tier: int) -> Optional[tuple[str, str]]:
    row = items_catalog.FINAL_ITEM_ROWS_BY_FAMILY_TIER.get((family_id, tier))
    if row is None:
        return None
    return row["id"], row["name"]


def _break_into_denominations(
    total_raw_units: int, denominations: Dict[str, RecoveryDenomination], tier: int
) -> List[RecoveredLine]:
    """
    Greedy "make change" breakdown of `total_raw_units` raw-equivalent units
    into the biggest processed denominations first, then whatever's left
    over at each smaller tier down to the leftover raw units themselves -
    e.g. 250 raw ore units -> "1 iron bar, 2 iron ingot, 2 iron ore" if
    those are the chain's own conversion ratios. Denominations worth 0 raw
    units (shouldn't happen, but guards a division by zero) are skipped.
    """
    ordered = sorted((d for d in denominations.values() if d.raw_units_per_one > 0),
                      key=lambda d: d.raw_units_per_one, reverse=True)
    remaining = total_raw_units
    lines: List[RecoveredLine] = []
    for denom in ordered:
        if remaining < denom.raw_units_per_one:
            continue
        qty = remaining // denom.raw_units_per_one
        remaining -= qty * denom.raw_units_per_one
        resolved = _concrete_id_and_name(denom.family_id, denom.category, tier)
        if resolved is None:
            continue
        concrete_id, name = resolved
        lines.append(RecoveredLine(denom.family_id, concrete_id, name, tier, denom.category, qty))
    return lines


@dataclass(frozen=True)
class RawMaterialRecovery:
    """One raw material's full recycling line for the popup: its full
    recoverable-chain total for ONE unit of the item, the yield% that
    applies to it, how many raw-equivalent units that yield produces, and
    the denomination breakdown of what's actually handed back."""

    raw_family_id: str
    raw_name: str
    total_units: int
    yield_breakdown: YieldBreakdown
    recovered_units: int
    recovered: List[RecoveredLine]
    # Units added by the worn-item minimum (data/item-conditions.json
    # "salvageMinimum"), already counted in recovered_units - 0 otherwise.
    minimum_bonus: int = 0


def resolve_salvage_preview(
    family_id: str, tier: int, character: dict, count: int = 1, condition: str = "new",
) -> List[RawMaterialRecovery]:
    """
    What recycling `count` unit(s) of `family_id` at `tier` would hand back
    to `character`, one entry per recoverable raw material family. A
    family's non-recoverable ingredient lines (firewood today) simply
    contribute nothing - they never appear here at all, per
    NON_RECOVERABLE_PROCESSED_FAMILIES.

    `condition` ("new"/"used"/"damaged"/"broken") subtracts a flat penalty from
    the yield (data/item-conditions.json "salvagePenalty"), floored at 0.
    Units * effective_yield% are rounded half-up at the end (x.5 rounds
    up, anything below rounds down) - never rounded between steps.

    A damaged or broken item whose recipe holds more than that condition's
    "salvageMinimum" minRawUnits raw units (per item) still gives back at
    least "units" of its most common raw material per item; the units added
    are in minimum_bonus.
    """
    if not is_salvageable(family_id):
        raise ValueError(f"Unknown recipe family: {family_id}")
    condition_penalty = CONDITION_PENALTY.get(condition, 0)

    if family_id in _RECIPES_BY_FAMILY:
        buckets = _accumulate_recovery(family_id, "processed", count)
    else:  # a fixed yield: handed back as raw units of the same tier
        buckets = {
            raw: _RecoveryBucket(units * count, {raw: RecoveryDenomination(raw, "raw", 1)})
            for raw, units in SALVAGE_YIELDS[family_id].items()
        }

    # Worn-item minimum: the most common raw material of a big enough
    # recipe (first one on a tie) always gives something back.
    minimum_family, minimum_units = None, 0
    minimum_rule = SALVAGE_MINIMUM.get(condition)
    if minimum_rule and buckets and count > 0:
        raw_per_item = sum(b.total_units for b in buckets.values()) / count
        if raw_per_item > minimum_rule["minRawUnits"]:
            minimum_family = max(buckets, key=lambda family: buckets[family].total_units)
            minimum_units = minimum_rule["units"] * count

    results: List[RawMaterialRecovery] = []
    for raw_family, bucket in buckets.items():
        yield_breakdown = resolve_yield(character, raw_family)
        effective_yield = max(yield_breakdown.total - condition_penalty, 0)
        # total_units * effective_yield% / 100, rounded half up.
        recovered_units = (bucket.total_units * effective_yield + 50) // 100
        minimum_bonus = 0
        if raw_family == minimum_family and recovered_units < minimum_units:
            minimum_bonus = minimum_units - recovered_units
            recovered_units = minimum_units
        recovered = _break_into_denominations(recovered_units, bucket.denominations, tier)
        raw_row = items_catalog.FINAL_ITEM_ROWS_BY_FAMILY_TIER.get((raw_family, tier))
        results.append(RawMaterialRecovery(
            raw_family_id=raw_family,
            raw_name=raw_row["name"] if raw_row else raw_family,
            total_units=bucket.total_units,
            yield_breakdown=yield_breakdown,
            recovered_units=recovered_units,
            recovered=recovered,
            minimum_bonus=minimum_bonus,
        ))
    return results


def flatten_recovery(recoveries: List[RawMaterialRecovery]) -> Dict[str, int]:
    """
    Every recovered line across every raw material, collapsed into one
    concrete-id -> qty dict - what actually needs crediting to the shared
    inventory.resources, regardless of which raw family or denomination
    tier it came from. Lines with qty 0 never occur
    (_break_into_denominations only emits a denomination it actually
    used), but summed defensively in case the same concrete id somehow
    appears under two raw families.
    """
    amounts: Dict[str, int] = {}
    for recovery in recoveries:
        for line in recovery.recovered:
            if line.qty > 0:
                amounts[line.concrete_id] = amounts.get(line.concrete_id, 0) + line.qty
    return amounts
