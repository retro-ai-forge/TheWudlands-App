"""Crafting: recipes and blueprints, the tools and ingredients a craft takes from
the active storage and the carried bags, auto-crafted intermediate steps,
durations, crafting XP, and starting and finishing a craft (docs/GAME-SYSTEMS.md,
"Crafting").
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional

from backend import condition, food, foraging, item_condition, items_catalog
from backend.db import get_database
from backend.players import (
    BUILD_PLAYER,
    STORAGE_COLLECTIONS,
    Player,
    _add_pc_status,
    _in_transaction,
    _inc_storage_balances,
    _instance_tier,
    _is_tracked_item,
    _new_instance,
    _pull_storage_items,
    _push_storage_items,
    _remove_pc_status,
    _set_pc_timer,
    _storage_coll,
    _storage_filter,
    _update_pc_active_craft,
)
from backend.resources_catalog import PROFESSION_RAW_FAMILIES

_RECIPES_PATH = Path(__file__).resolve().parent / "data" / "craft-recipes.json"


def _load_recipes() -> dict[str, dict]:
    data = json.loads(_RECIPES_PATH.read_text())
    return {row["familyId"]: row for row in data}


# Loaded once at import time, same pattern as the other catalog modules.
_RECIPES_BY_FAMILY: dict[str, dict] = _load_recipes()


def _load_blueprint_ids() -> dict[tuple[str, int], str]:
    path = Path(__file__).resolve().parent / "data" / "base-blueprint.json"
    data = json.loads(path.read_text())
    return {(row["familyId"], row["tier"]): row["id"] for row in data}


# A recipe's blueprintFamilyId (when set) gates crafting on the character
# having learned that blueprint - resolved the same family+tier -> concrete
# id way as ingredients and outputs.
_BLUEPRINT_ID_BY_FAMILY_TIER: dict[tuple[str, int], str] = _load_blueprint_ids()


# Blueprints span tiers 1-6, same as every other tiered catalog.
_BLUEPRINT_MAX_TIER = 6


def _owns_blueprint_at_or_above(character: dict, blueprint_family_id: str, tier: int) -> bool:
    """
    A blueprint learned at `tier` or higher satisfies crafting at `tier` -
    a character who's learned the more advanced version of a recipe
    already knows how to make the simpler one too, same "any tier works,
    no minimum" rule _resolve_tool_for_craft already applies to tools.
    Checks every tier from `tier` up to the highest one that exists for
    this family, not just an exact match.
    """
    owned = character.get("blueprints", [])
    for t in range(tier, _BLUEPRINT_MAX_TIER + 1):
        blueprint_id = _BLUEPRINT_ID_BY_FAMILY_TIER.get((blueprint_family_id, t))
        if blueprint_id is not None and blueprint_id in owned:
            return True
    return False


# Where crafting may take from (besides the active storage's own stacked
# balances): instances the character wears or carries, plus the ones in its
# home or camp storage (merged into gear.items for the resolution).
CRAFT_HELD_LOCATIONS = ("backpack", "body", "saddlepack", "cart", "home", "camp")


CRAFT_CARRIED_BUCKETS = ("backpack", "saddlepack", "cart")


def _craft_storage_type(character: dict) -> Optional[str]:
    """The storage crafting works from: home when free, camp while resting
    on an adventure; None when crafting isn't possible (on the road)."""
    availability = character.get("availability", {}) or {}
    if not availability.get("inAdventure", False):
        return "home"
    return "camp" if availability.get("resting", False) else None


def _split_craft_take(
    totals: Dict[str, int], storage_balances: Dict[str, int], carried: Dict[str, Dict[str, int]]
) -> Optional[tuple[Dict[str, int], Dict[str, Dict[str, int]]]]:
    """Splits what a craft takes ({id: qty}) between the active storage
    (first) and the carried backpack/saddlepack/cart balances, in that
    order. Returns (from_storage, {bucket: {id: qty}}) or None if they
    don't hold enough together."""
    from_storage: Dict[str, int] = {}
    from_carried: Dict[str, Dict[str, int]] = {}
    for concrete_id, qty in totals.items():
        take = min(storage_balances.get(concrete_id, 0), qty)
        if take:
            from_storage[concrete_id] = take
        remaining = qty - take
        for bucket in CRAFT_CARRIED_BUCKETS:
            if remaining <= 0:
                break
            take = min((carried.get(bucket) or {}).get(concrete_id, 0), remaining)
            if take:
                from_carried.setdefault(bucket, {})[concrete_id] = take
                remaining -= take
        if remaining > 0:
            return None
    return from_storage, from_carried


async def _take_stacks(
    db, address: str, character: dict, storage: str, takes: Dict[str, int]
) -> Optional[dict]:
    """Takes from stacks ({id: count}) as a craft would, the active storage first,
    then the carried bags: for a rune bound to the soul and for blueprint chips.
    The storage is written here; what the bags give is returned as an update of
    the character's document ({} when nothing), for the caller to write with its
    own. None when they don't hold enough together; nothing is taken then."""
    carried = {bag: dict(character["gear"]["itemBalances"].get(bag) or {}) for bag in CRAFT_CARRIED_BUCKETS}
    stored = await _storage_coll(db, storage).find_one(_storage_filter(address, character["id"])) or {}
    split = _split_craft_take(takes, stored.get("itemBalances", {}), carried)
    if split is None:
        return None
    from_storage, from_bags = split
    await _inc_storage_balances(db, storage, address, character["id"], {i: -n for i, n in from_storage.items()})
    update: dict = {}
    for bag, taken in from_bags.items():
        for item_id, count in taken.items():
            path = f"gear.itemBalances.{bag}.{item_id}"
            if carried[bag][item_id] > count:
                update.setdefault("$inc", {})[path] = -count
            else:
                update.setdefault("$unset", {})[path] = ""
    return update


def _resolve_tool_for_craft(character: dict, tool_families: List[str], tier: int) -> Optional[tuple]:
    """
    For something a craft needs but doesn't use up - a recipe's "tool", or an
    ingredient's kept "final" alternative such as a dagger - a piece the
    character can use. Every such family is a condition-tracked item
    (tests/test_craft_tiers.py checks the recipes), at least the recipe's
    `tier`: a tool only crafts recipes at its own tier or below. Tried in
    `tool_families` order - craft-recipes.json lists a multi-option tool
    cheapest first.

    ("owned", None) when one of the family already sits at "crafting" -
    borrowed by an earlier step of the same chain: one furnace smelts the
    ingot and then the bar. ("instance_move", instance_id, source, slot_ref)
    for the most worn eligible piece the character holds (CRAFT_HELD_LOCATIONS:
    worn, carried, or in the active storage, which start_craft merges into
    gear.items), so a fresh one stays fresh - never a broken one
    (item_condition.is_wreck); `source` and `slot_ref` say where
    it goes back. None when there is none.
    """
    held_items = character.get("gear", {}).get("items", []) or []
    for family_id in tool_families:
        if any(i.get("familyId") == family_id and i.get("location") == "crafting" for i in held_items):
            return ("owned", None)
        candidates = [
            i for i in held_items
            if i.get("familyId") == family_id and i.get("location") in CRAFT_HELD_LOCATIONS
            and (_instance_tier(i) or 0) >= tier and not item_condition.is_wreck(i)
        ]
        if candidates:
            worst = min(candidates, key=lambda i: i.get("quality", 0))
            return ("instance_move", worst["instanceId"], worst.get("location"), worst.get("slotRef") or [])
    return None


def _borrow(character: dict, found: tuple, count: int) -> Optional[dict]:
    """A piece _resolve_tool_for_craft found, borrowed for a craft of `count`
    items: {instanceId, source, slotRef, wear}. `wear`, 0 or 1 condition level,
    is one roll per craft (item_condition.crafting_tool_chance), applied when
    the craft is collected. Marked at "crafting" on the working `character`, so
    no later step of the same chain picks it again. None for a piece an earlier
    step borrowed already ("owned")."""
    if found[0] != "instance_move":
        return None
    _kind, instance_id, source, slot_ref = found
    for instance in character.get("gear", {}).get("items", []):
        if instance.get("instanceId") == instance_id:
            instance["location"] = "crafting"
            break
    wear = 1 if item_condition.roll(item_condition.crafting_tool_chance(count)) else 0
    return {"instanceId": instance_id, "source": source, "slotRef": slot_ref, "wear": wear}


# --- Crafting duration ---
# Pure linear scaling, no floor - one unit's duration is exactly
# CRAFT_SECONDS_PER_RAW times the recipe's own FULL raw-material chain
# total (_resolve_recipe_full_chain_raw_total, below - the same metric
# _assembly_bonus_xp already uses for the README's final-item XP), not
# just its direct ingredients: a recipe built from a lot of raw material
# takes longer to craft than one built from very little, even if most of
# that raw material was actually spent on an earlier processing step. A
# genuinely blueprint-gated recipe's finishing step uses the same rate but
# each unit is capped at CRAFT_BLUEPRINT_MAX_SECONDS so a top-tier item
# doesn't take an absurd real-world duration; an ordinary processing
# recipe's own per-unit time is never capped. `tier` multiplies both the
# per-raw rate AND the blueprint cap linearly - T1 is exactly this base
# rate/cap, T2 is double both, ..., T6 is six times both - a higher tier
# item is both slower per raw material to work AND allowed to take
# proportionally longer at the finishing step before the cap kicks in.
# A batch of `count` units takes exactly `count` times one unit's own
# (tier-scaled, possibly capped) duration - the cap protects one
# absurdly expensive single item, not a big batch of reasonably-priced
# ones. See _craft_duration_seconds.
CRAFT_SECONDS_PER_RAW = 30  # T1: 30s of craft time per raw material in the full chain


CRAFT_BLUEPRINT_MAX_SECONDS = 3600  # T1: 1 hour hard cap per unit on the blueprint finishing time


def _craft_step_duration_seconds(recipe: dict, family_id: str, tier: int, character: dict, count: int) -> int:
    """
    How long ONE auto-crafted INTERMEDIATE step of a craft chain takes
    (see _resolve_craft_chain) - every step except the actually-requested
    item itself, which uses _craft_final_duration_seconds instead (see
    _craft_chain_duration_seconds, which combines the two). Scaled by
    this recipe's own DIRECT raw-material total only (same one-level
    scoping _resolve_recipe_direct_raw_totals already uses for XP), not
    its full recursive chain - a "processed" ingredient contributes
    nothing here, since its own raw-material time is already paid by ITS
    OWN separate step elsewhere in the same chain. A step already fully
    covered by owned stock never makes it into `steps` at all (see
    _resolve_craft_chain's own owned-first accounting), contributing zero
    time - this is the fix for an auto-crafted intermediate being charged
    as if its own raw materials were being smelted twice. Then scaled by
    `tier` (T1 = 1x, ..., T6 = 6x the base rate and the blueprint cap
    alike), THEN multiplied by `count`.
    """
    direct_total = sum(_resolve_recipe_direct_raw_totals(family_id, 1, character).values())
    per_unit_seconds = CRAFT_SECONDS_PER_RAW * tier * direct_total
    if recipe.get("blueprintFamilyId"):
        per_unit_seconds = min(per_unit_seconds, CRAFT_BLUEPRINT_MAX_SECONDS * tier)
    return per_unit_seconds * count


def _craft_final_duration_seconds(recipe: dict, family_id: str, tier: int, character: dict, count: int) -> int:
    """
    How long the actually-REQUESTED item's own step takes - always the
    item's full RECURSIVE raw-material chain (_resolve_recipe_full_chain_
    raw_total, same metric _assembly_bonus_xp already uses), capped, never
    the direct-only total _craft_step_duration_seconds uses for an
    auto-crafted intermediate. This is deliberate, separate "assembly/
    craftsmanship" time - forging a finished hauberk from metal bars and
    rings still takes real effort proportional to how big the whole item
    is, whether or not those bars happened to already be sitting in the
    vault; owning them removes the SMELTING time (that step just never
    runs), not the forging time. Same formula a plain single-recipe craft
    (nothing to auto-craft, chain of exactly one step) always used before
    this feature existed - crafting one step at a time manually still
    costs exactly this for whichever item you're actually asking for at
    that moment, same as it always has.
    """
    full_chain_total = _resolve_recipe_full_chain_raw_total(family_id, 1, character)
    per_unit_seconds = CRAFT_SECONDS_PER_RAW * tier * full_chain_total
    if recipe.get("blueprintFamilyId"):
        per_unit_seconds = min(per_unit_seconds, CRAFT_BLUEPRINT_MAX_SECONDS * tier)
    return per_unit_seconds * count


def _craft_chain_duration_seconds(steps: List[dict], character: dict) -> int:
    """
    Total time for a whole chain plan (see _resolve_craft_chain) - every
    auto-crafted intermediate step's own direct-ingredients-only duration
    (_craft_step_duration_seconds - a step fully covered by owned stock is
    never in `steps` to begin with, so it contributes nothing, fixing the
    "already own the processed ingredient, still charged as if smelting
    the ore too" double-count), PLUS the actually-requested item's own
    step (always `steps[-1]` - see _resolve_craft_chain's own post-order
    guarantee), which always uses its full recursive chain instead
    (_craft_final_duration_seconds) - added separately on top, not
    replaced by the direct-only treatment every OTHER step gets.
    """
    if not steps:
        return 0
    total = 0
    for step in steps[:-1]:
        recipe = _RECIPES_BY_FAMILY.get(step["familyId"])
        if recipe is None:
            continue
        total += _craft_step_duration_seconds(recipe, step["familyId"], step["tier"], character, step["count"])
    final_step = steps[-1]
    final_recipe = _RECIPES_BY_FAMILY.get(final_step["familyId"])
    if final_recipe is not None:
        total += _craft_final_duration_seconds(
            final_recipe, final_step["familyId"], final_step["tier"], character, final_step["count"]
        )
    return total


# Cumulative "Total XP" needed to REACH each level, 1-30 - index i (0-based)
# holds level (i+1)'s threshold. The one table of profession levels, hard-coded
# here (decided 2026-12-12): docs/PLAYERS.md "Profession Levels" shows it and
# app/lib/characterOptions.ts PROFESSION_LEVEL_XP copies it for the professions
# dialog - tests/test_profession_levels.py checks both.
_PROFESSION_LEVEL_TOTAL_XP = [
    0, 100, 220, 360, 540, 740, 1000, 1300, 1600, 2100,
    2600, 3200, 4000, 4800, 5900, 7200, 8700, 11000, 13000, 15000,
    19000, 23000, 27000, 33000, 39000, 47000, 57000, 68000, 82000, 100000,
]


def _profession_level_for_xp(total_xp: int) -> int:
    """Highest level (1-30) whose cumulative Total XP threshold `total_xp`
    has reached or passed, per _PROFESSION_LEVEL_TOTAL_XP above."""
    level = 1
    for i, threshold in enumerate(_PROFESSION_LEVEL_TOTAL_XP):
        if total_xp >= threshold:
            level = i + 1
    return level


def _profession_daily_xp_cap(level: int) -> int:
    """
    30% of the XP cost of advancing from `level` to `level + 1` (the
    "Diff" of the next level in docs/PLAYERS.md's table) - grinding
    the same craft over and over, in any number of batches or one single
    large one, can't earn a profession more than this much XP in one UTC
    calendar day. Scales up as a profession advances (a level 20
    profession's daily cap is much larger than a level 1's, whose cap is
    30% of 100 = 30) rather than staying a fixed number forever. Level 30
    has no "next level" cost to measure - reuses the cost of reaching 30
    itself, so play at the level cap still earns some capped XP instead of
    none.
    """
    idx = min(max(level, 1), 30)
    if idx >= 30:
        diff = _PROFESSION_LEVEL_TOTAL_XP[29] - _PROFESSION_LEVEL_TOTAL_XP[28]
    else:
        diff = _PROFESSION_LEVEL_TOTAL_XP[idx] - _PROFESSION_LEVEL_TOTAL_XP[idx - 1]
    return round(diff * 0.30)


def _profession_xp_grant_set_ops(
    character: dict, grants: Dict[str, int], prefix: str = ""
) -> Dict[str, object]:
    """
    Turns {"exp1": 12, "exp2": 4}-style raw XP grants (see
    _crafting_xp_increments's raw-material XP and finish_craft's
    assembly-bonus grant) into concrete "$set" entries under `prefix`
    (either "" for the plain-elemMatch update shape, or
    "" for the array-filter shape start_craft/
    finish_craft also use when an instance-tracked tool is involved) -
    applying the 30%-of-current-level-cost daily XP cap
    (_profession_daily_xp_cap, tracked per profession slot in
    profession.dailyXp) and re-deriving that slot's level
    (_profession_level_for_xp) from the resulting total.

    $set rather than $inc: both the capped delta and the resulting level
    depend on the character's own current state (current level, today's
    already-granted amount), not just a fixed increment - so this always
    needs the freshly-read `character` dict the caller already has in
    hand, same accepted pre-read-then-write style the rest of this file's
    capacity/precondition checks already use. The cap applies to the WHOLE
    grant at once regardless of how it was earned - a single 50-unit batch
    craft is clamped exactly the same as 50 separate 1-unit crafts would
    be, never a bigger allowance for a bigger batch.
    """
    profession = character.get("profession", {})
    today = datetime.now(timezone.utc).date().isoformat()
    ops: Dict[str, object] = {}
    for exp_key, amount in grants.items():
        if not amount:
            continue
        n = exp_key[-1]
        slot = f"prof{n}"
        current_xp = profession.get(exp_key, 0)
        current_level = profession.get(f"lvl{n}") or 1
        daily = (profession.get("dailyXp") or {}).get(slot) or {}
        gained_today = daily.get("gained", 0) if daily.get("date") == today else 0
        cap = _profession_daily_xp_cap(current_level)
        granted = min(amount, max(0, cap - gained_today))
        ops[f"{prefix}profession.dailyXp.{slot}"] = {"date": today, "gained": gained_today + granted}
        if granted <= 0:
            continue
        new_xp = current_xp + granted
        ops[f"{prefix}profession.{exp_key}"] = new_xp
        ops[f"{prefix}profession.lvl{n}"] = _profession_level_for_xp(new_xp)
    return ops


def _ingredient_tier_ids(family_id: str, tier: int) -> List[str]:
    """Concrete ids that can fill a `family_id` requirement at `tier`: the
    exact tier first, then every higher tier in order - a higher-tier
    material (raw, processed, or a consumed final item) can always stand in
    for a lower-tier requirement; the craft's own tier, the lowest one
    allowed, decides the outcome. Raises ValueError when the family has no
    row at `tier` at all."""
    if items_catalog.FINAL_ITEM_ROWS_BY_FAMILY_TIER.get((family_id, tier)) is None:
        raise ValueError(f"No tier {tier} id for ingredient family {family_id}")
    ids = []
    for t in range(tier, 7):
        row = items_catalog.FINAL_ITEM_ROWS_BY_FAMILY_TIER.get((family_id, t))
        if row is not None:
            ids.append(row["id"])
    return ids


def _take_across_tiers(ids: List[str], qty: int, balances: Dict[str, int]) -> Optional[List[tuple]]:
    """Covers `qty` from `balances` over `ids` - the exact tier first, then the
    higher ones, saving the best material for last. [(concrete_id, qty), ...],
    or None if all of them together fall short."""
    if sum(balances.get(i, 0) for i in ids) < qty:
        return None
    parts = []
    remaining = qty
    for concrete_id in ids:
        take = min(balances.get(concrete_id, 0), remaining)
        if take:
            parts.append((concrete_id, take))
            remaining -= take
    return parts


def _resolve_ingredient_option(
    option: dict, tier: int, character: dict, stock: Dict[str, int], count: int
) -> Optional[dict]:
    """
    Whether ONE option of an ingredient - a plain ingredient's only one, or one
    of its "alternatives", e.g. carcass's bone_blade used up or dagger kept -
    can be met for a batch of `count` from `stock`. A used-up option's quantity
    scales with `count`; a kept one (a dagger, the only kind: an item) works
    like a tool, one is enough. None if it can't; else {"held": True, "found":
    <the piece, as _resolve_tool_for_craft finds it>} or {"held": False,
    "parts": [(concrete_id, qty), ...]} to take (_take_across_tiers).
    """
    category = option["category"]
    if category not in ("raw", "processed", "final"):
        raise ValueError(f"Unsupported ingredient category: {category}")
    if not option.get("consumed", True):
        if category != "final":
            raise ValueError(f"Only an item can be a kept ingredient, not {option['familyId']}")
        found = _resolve_tool_for_craft(character, [option["familyId"]], tier)
        return None if found is None else {"held": True, "found": found}
    parts = _take_across_tiers(_ingredient_tier_ids(option["familyId"], tier), option["qty"] * count, stock)
    return None if parts is None else {"held": False, "parts": parts}


def _choose_ingredient_option(
    options: List[dict], tier: int, character: dict, stock: Dict[str, int], count: int
) -> Optional[dict]:
    """The option of one ingredient a craft uses (its plan, see
    _resolve_ingredient_option): a kept one first (it costs nothing), then the
    first used-up one in stock, in the listed order - the order
    recipe-viewer.template.html's pickBestAlternative uses, so what the viewer
    shows as craftable is what crafting accepts. None if no option can be met."""
    kept = [o for o in options if not o.get("consumed", True)]
    used = [o for o in options if o.get("consumed", True)]
    for option in kept + used:
        plan = _resolve_ingredient_option(option, tier, character, stock, count)
        if plan is not None:
            return plan
    return None


def _resolve_craft_chain(
    family_id: str, tier: int, count: int, character: dict, stock: Dict[str, int]
) -> Optional[tuple[List[dict], Dict[str, int], List[dict]]]:
    """
    Plans a one-shot craft of `count` units of `family_id`@`tier`. A
    "processed" ingredient that isn't in `stock` is made from ITS OWN recipe
    first, recursively, down to raw materials: what is in stock is used first,
    only the shortfall is made.

    `stock` ({id: qty}: the active storage plus the carried bags) and
    `character` (with its own copy of gear.items, the active storage's items
    merged in) are working copies that this call and its recursive calls
    change as each step commits - what a step takes leaves `stock`, a borrowed
    tool moves to "crafting" on `character` (_borrow) - so nothing is used
    twice. Pass the same objects through every call.

    None if anything in the tree can't be met: a raw material short at some
    leaf, a missing tool or an unlearned blueprint, for any step. Otherwise
    `(steps, takes, borrowed)`. `steps`: what finish_craft runs, deepest
    ingredient first, the requested item last, each `{familyId, tier, count,
    takes, borrowedInstances}` - `takes` what the step uses up ({id: qty},
    intermediates made by earlier steps included), `borrowedInstances` the
    tools it borrows (_borrow: its "tool" and a kept ingredient such as a
    dagger). `takes`: the total to take from the storage and the bags (an
    intermediate is made, not taken). `borrowed`: every step's tools.
    """
    recipe = _RECIPES_BY_FAMILY.get(family_id)
    if recipe is None:
        return None
    steps: List[dict] = []
    takes: Dict[str, int] = {}
    borrowed: List[dict] = []
    step_takes: Dict[str, int] = {}
    step_borrowed: List[dict] = []

    # The step's own tool. One an earlier step of the chain borrowed does this
    # step too, with no further wear.
    tool = recipe.get("tool")
    if tool:
        found = _resolve_tool_for_craft(character, [tool] if isinstance(tool, str) else tool, tier)
        if found is None:
            return None
        move = _borrow(character, found, count)
        if move:
            step_borrowed.append(move)

    blueprint_family_id = recipe.get("blueprintFamilyId")
    if blueprint_family_id is not None and not _owns_blueprint_at_or_above(character, blueprint_family_id, tier):
        return None

    # `made`: how much of an id in `stock` an earlier step will make (it isn't
    # there yet), so `takes` counts only what is really taken.
    made: Dict[str, int] = {}
    for ingredient in recipe["ingredients"]:
        options = ingredient.get("alternatives") or [ingredient]
        plan = _choose_ingredient_option(options, tier, character, stock, count)
        if plan is None:
            # Only a used-up "processed" option can be made; a raw or final one can't.
            target = next((o for o in options if o.get("consumed", True) and o["category"] == "processed"), None)
            if target is None:
                return None
            row = items_catalog.FINAL_ITEM_ROWS_BY_FAMILY_TIER.get((target["familyId"], tier))
            # All of it in stock counts, the exact tier and higher ones; only
            # the rest is made, at the exact tier.
            shortfall = target["qty"] * count - sum(
                stock.get(i, 0) for i in _ingredient_tier_ids(target["familyId"], tier)
            )
            sub = _resolve_craft_chain(target["familyId"], tier, shortfall, character, stock) \
                if row is not None and shortfall > 0 else None
            if sub is None:
                return None
            sub_steps, sub_takes, sub_borrowed = sub
            steps.extend(sub_steps)
            borrowed.extend(sub_borrowed)
            for concrete_id, qty in sub_takes.items():
                takes[concrete_id] = takes.get(concrete_id, 0) + qty
            stock[row["id"]] = stock.get(row["id"], 0) + shortfall
            made[row["id"]] = made.get(row["id"], 0) + shortfall
            plan = _choose_ingredient_option(options, tier, character, stock, count)
            if plan is None:
                return None
        if plan["held"]:
            move = _borrow(character, plan["found"], count)
            if move:
                step_borrowed.append(move)
            continue
        for concrete_id, qty in plan["parts"]:
            stock[concrete_id] -= qty
            step_takes[concrete_id] = step_takes.get(concrete_id, 0) + qty
            from_made = min(qty, made.get(concrete_id, 0))
            made[concrete_id] = made.get(concrete_id, 0) - from_made
            if qty > from_made:
                takes[concrete_id] = takes.get(concrete_id, 0) + qty - from_made

    borrowed.extend(step_borrowed)
    steps.append({"familyId": family_id, "tier": tier, "count": count, "takes": step_takes,
                  "borrowedInstances": step_borrowed})
    return steps, takes, borrowed


def _resolve_recipe_output(family_id: str, tier: int) -> Optional[tuple[dict, bool]]:
    """
    Resolves a recipe's output to a concrete {"id", "name"} row via the
    unified items_catalog. Returns (output_row, False) — the bool is kept
    for backward compatibility but is always False now that all outputs
    (raw, processed, tools, final items) go to itemBalances.
    """
    output_row = items_catalog.resolve_output_row(family_id, tier)
    if output_row is not None:
        return output_row, False
    return None


def _resolve_recipe_direct_raw_totals(family_id: str, count: int, character: dict) -> Dict[str, int]:
    """
    This recipe's own DIRECT ingredients only, at this one crafting step -
    deliberately NOT recursive (unlike a full chain expansion): a
    "processed" ingredient (e.g. dagger's metal_bar) contributes nothing
    here, since its own raw materials already paid out XP whenever THAT
    was crafted as its own separate step - same one-level "Materials"
    scoping the recipe viewer's own Materials section uses, just for XP
    instead of display. A recipe with no direct "raw" ingredient at all
    (dagger's only ingredient is processed) earns no raw-material XP from
    this step.

    An "alternatives" slot (e.g. carcass's bone_blade-or-dagger choice)
    resolves via the same priority _resolve_ingredient_option uses (prefer
    an already-owned unconsumed option) so this reflects what THIS craft
    actually used - an unconsumed "final" choice contributes nothing
    either way, same as a "final"/"final_unresolved" ingredient never
    contributes (a held tool, or another already-crafted item that earned
    its own XP when IT was crafted).
    """
    recipe = _RECIPES_BY_FAMILY.get(family_id)
    if recipe is None:
        return {}
    held_items = character.get("gear", {}).get("items", []) or []
    totals: Dict[str, int] = {}
    for ing0 in recipe["ingredients"]:
        options = ing0["alternatives"] if "alternatives" in ing0 else [ing0]
        chosen = None
        for opt in options:
            if opt.get("consumed", True):
                continue
            family = items_catalog.ITEM_FAMILIES_BY_ID.get(opt["familyId"])
            if family and family.needs_item_definition and any(
                item.get("familyId") == opt["familyId"] and item.get("location") in ("backpack", "body", "home", "saddlepack", "crafting")
                for item in held_items
            ):
                chosen = opt
                break
        if chosen is None:
            chosen = next((opt for opt in options if opt.get("consumed", True)), None)
        if chosen is None or chosen["category"] != "raw":
            continue
        totals[chosen["familyId"]] = totals.get(chosen["familyId"], 0) + chosen["qty"] * count
    return totals


def _crafting_xp_increments(character: dict, family_id: str, count: int) -> Dict[str, int]:
    """
    Raw-material XP - see the README's "Crafting XP" section - scoped to
    this recipe's own direct ingredients (see
    _resolve_recipe_direct_raw_totals) - a recipe with no direct raw
    ingredient (e.g. dagger, which only needs processed metal_bar) earns
    none; the raw materials it's ultimately built from already paid out
    when the processed intermediate was crafted as its own step. Each raw
    family used grants XP equal to the amount consumed to EVERY profession
    slot (prof1/2/3) whose profession works that family
    (data/profession-raw-families.json) - a single craft can pay out to more
    than one profession slot at once if the recipe's raw materials span more
    than one profession. Returns {"exp1": ..., "exp2":
    ..., "exp3": ...} deltas to add, only for slots that actually gained
    something. Paid out at start_craft time (see there) - the separate
    final-item assembly bonus (_assembly_bonus_xp) pays out at finish_craft
    instead.
    """
    raw_totals = _resolve_recipe_direct_raw_totals(family_id, count, character)
    if not raw_totals:
        return {}
    profession = character.get("profession", {})
    increments: Dict[str, int] = {}
    for prof_key, exp_key in (("prof1", "exp1"), ("prof2", "exp2"), ("prof3", "exp3")):
        families = PROFESSION_RAW_FAMILIES.get(profession.get(prof_key) or "", ())
        gained = sum(qty for fam, qty in raw_totals.items() if fam in families)
        if gained:
            increments[exp_key] = gained
    return increments


def _resolve_recipe_full_chain_raw_total(
    family_id: str, count: int, character: dict, seen: frozenset = frozenset()
) -> int:
    """
    Recursively expands a recipe's ingredients down through every
    "processed" sub-recipe to a single raw-material total across its
    *full* creation chain - used only for the final-item assembly bonus
    (see _assembly_bonus_xp), which the README defines as
    `10% x this total x tier`. Deliberately different from
    _resolve_recipe_direct_raw_totals (which only earns XP for one step's
    own direct raw ingredients, paid out every time that step runs): this
    total re-counts raw materials already paid out at an earlier step, by
    design - the assembly bonus rewards finishing the whole item, not just
    its last step.

    Same alternatives-resolution priority as
    _resolve_recipe_direct_raw_totals (prefer an already-owned unconsumed
    option) and the same "final"/"final_unresolved" skip (a held tool or
    another crafted item already earned its own XP when IT was crafted).
    `seen` guards against a pathological recipe cycle looping forever.
    """
    if family_id in seen:
        return 0
    recipe = _RECIPES_BY_FAMILY.get(family_id)
    if recipe is None:
        return 0
    seen = seen | {family_id}
    held_items = character.get("gear", {}).get("items", []) or []
    total = 0
    for ing0 in recipe["ingredients"]:
        options = ing0["alternatives"] if "alternatives" in ing0 else [ing0]
        chosen = None
        for opt in options:
            if opt.get("consumed", True):
                continue
            family = items_catalog.ITEM_FAMILIES_BY_ID.get(opt["familyId"])
            if family and family.needs_item_definition and any(
                item.get("familyId") == opt["familyId"] and item.get("location") in ("backpack", "body", "home", "saddlepack", "crafting")
                for item in held_items
            ):
                chosen = opt
                break
        if chosen is None:
            chosen = next((opt for opt in options if opt.get("consumed", True)), None)
        if chosen is None:
            continue
        qty = chosen["qty"] * count
        if chosen["category"] == "raw":
            total += qty
        elif chosen["category"] == "processed":
            total += _resolve_recipe_full_chain_raw_total(chosen["familyId"], qty, character, seen)
        # "final"/"final_unresolved": a held tool or another crafted item - already earned its own XP, skip.
    return total


def _assembly_bonus_xp(recipe: dict, family_id: str, tier: int, count: int, character: dict) -> int:
    """
    The README's "Final-item XP": finishing a genuinely blueprint-gated
    item (recipe.blueprintFamilyId set) pays a flat, tier-scaled bonus -
    `10% x the item's full raw-material chain x tier` - on top of whatever
    raw-material XP was already earned crafting its ingredients along the
    way. Returns 0 for a recipe with no blueprintFamilyId (a plain
    processing step - refining ore, tanning leather, etc. - never earns
    this). Not tied to a fixed profession the way raw-material XP is -
    always goes to whichever profession slot the player has marked "prime"
    (see set_prime_profession), decided per-character rather than
    per-craft; the caller resolves which slot that is (defaulting to
    "prof1" until the player ever picks one - see finish_craft) and
    credits the returned amount there.
    """
    if not recipe.get("blueprintFamilyId"):
        return 0
    full_chain_total = _resolve_recipe_full_chain_raw_total(family_id, count, character)
    return round(0.10 * full_chain_total * tier)


class CraftRefused(Exception):
    """start_craft can't start this craft - the message says why (shown to
    the player as-is)."""


def _validate_recipe(family_id: str, tier: int) -> tuple[dict, dict, bool]:
    """Shared start_craft/finish_craft validation: known recipe, known tier
    row. Raises ValueError otherwise. Returns
    (recipe, output_row, output_is_processed_resource)."""
    recipe = _RECIPES_BY_FAMILY.get(family_id)
    if recipe is None:
        raise ValueError(f"Unknown recipe family: {family_id}")
    resolved_output = _resolve_recipe_output(family_id, tier)
    if resolved_output is None:
        raise ValueError(f"No tier {tier} row for family {family_id}")
    output_row, output_is_processed = resolved_output
    return recipe, output_row, output_is_processed


@_in_transaction
async def start_craft(
    address: str, character_id: str, family_id: str, tier: int, count: int = 1
) -> Optional[Player]:
    """Start a craft (see _start_craft). Crafting stops the healing clock
    (backend.condition) - a character only heals while free. One
    transaction: materials and tools taken, craft started and healing
    paused all land together, or nothing does."""
    result = await _start_craft(address, character_id, family_id, tier, count)
    if result is not None:
        await condition.pause_healing(address, character_id)
    return result


def _craft_refusal(character: dict, family_id: str, count: int) -> Optional[str]:
    """Why the character can't start this craft now, or None: dead (only the
    life state counts, the soulless may craft), busy crafting or foraging, on
    the road, or a fresh dish that isn't one, or was eaten today."""
    name = character.get("firstName") or "This character"
    if condition.is_dead(character):
        return f"{name}'s hands are cold and still. The dead work no bench and forge no steel."
    active = (character.get("crafting") or {}).get("activeCraft")
    if active:
        ready = datetime.fromisoformat(active["readyAt"]) <= datetime.now(timezone.utc)
        return "Collect the finished craft first." if ready else "Already crafting."
    # A fresh dish is eaten the moment it's collected (backend.food): one at
    # a time, and each dish once per character per day.
    if food.is_fresh(family_id):
        if count != 1:
            return "A fresh dish is eaten right away - cook one at a time."
        again = food.next_fresh_meal(character, family_id)
        if again is not None:
            return f"{name} has had this dish already today - again from {again:%Y-%m-%d %H:%M} UTC."
    if _craft_storage_type(character) is None:
        return "Out on a story - crafting only works at home or at a rest camp."
    if foraging.forage_active(character):
        return "Away foraging."
    return None


@dataclass
class _Workshop:
    """What a craft works from: the active storage (home, or camp while resting)
    and the carried bags. `character` has its blueprints and the storage's items
    beside its own, for finding tools (CRAFT_HELD_LOCATIONS)."""

    storage: str
    character: dict
    storage_items: list
    storage_balances: Dict[str, int]
    carried: Dict[str, Dict[str, int]]

    def stock(self) -> Dict[str, int]:
        """Every stacked material at hand, storage and bags together."""
        stock = dict(self.storage_balances)
        for balances in self.carried.values():
            for concrete_id, qty in balances.items():
                stock[concrete_id] = stock.get(concrete_id, 0) + qty
        return stock


async def _workshop(db, address: str, character_id: str, character: dict) -> _Workshop:
    storage = _craft_storage_type(character)
    stored = await _storage_coll(db, storage).find_one(_storage_filter(address, character_id)) or {}
    blueprints = await db.character_blueprints.find_one({"address": address, "characterId": character_id}) or {}
    gear = character["gear"]
    return _Workshop(
        storage=storage,
        character={
            **character,
            "blueprints": blueprints.get("blueprints", []),
            "gear": {**gear, "items": [dict(i) for i in gear["items"] + stored.get("items", [])]},
        },
        storage_items=stored.get("items", []),
        storage_balances=dict(stored.get("itemBalances", {})),
        carried={bucket: dict(gear["itemBalances"].get(bucket) or {}) for bucket in CRAFT_CARRIED_BUCKETS},
    )


def _chain_xp(character: dict, steps: List[dict]) -> Dict[str, int]:
    """Raw-material crafting XP for every step of the chain: an intermediate
    earns what crafting it on its own would have (capped per day when paid,
    _profession_xp_grant_set_ops)."""
    grants: Dict[str, int] = {}
    for step in steps:
        for exp_key, amount in _crafting_xp_increments(character, step["familyId"], step["count"]).items():
            grants[exp_key] = grants.get(exp_key, 0) + amount
    return grants


async def _start_craft(
    address: str, character_id: str, family_id: str, tier: int, count: int = 1
) -> Optional[Player]:
    """
    Begins crafting `count` units of `family_id` at `tier` in one batch for one
    of `address`'s characters, one job at a time. _resolve_craft_chain plans the
    whole ingredient tree at once: what is owned is used first, a missing
    "processed" ingredient is made from raw by a step of its own. What the
    steps use up moves from the active storage, then from the carried
    backpack/saddlepack/cart (_Workshop), into the character's
    crafting.itemBalances, and every borrowed tool moves to location
    "crafting"; one timer runs for all the steps together
    (_craft_chain_duration_seconds). Raw-material crafting XP is paid now, for
    every step; the assembly bonus when the craft is collected (finish_craft).

    Raises ValueError for an unknown recipe or `count < 1`, and CraftRefused
    when the character can't craft it now (_craft_refusal) or something is
    missing.
    """
    if count < 1:
        raise ValueError("count must be at least 1")
    _validate_recipe(family_id, tier)
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        raise CraftRefused("Character not found.")
    refusal = _craft_refusal(character, family_id, count)
    if refusal:
        raise CraftRefused(refusal)

    shop = await _workshop(db, address, character_id, character)
    chain = _resolve_craft_chain(family_id, tier, count, shop.character, shop.stock())
    if chain is None:
        raise CraftRefused(
            f"Missing ingredients, tool or blueprint for that - looked in {shop.storage} storage"
            " and the carried backpack/saddlepack/cart."
        )
    steps, takes, borrowed = chain
    split = _split_craft_take(takes, shop.storage_balances, shop.carried)
    if split is None:
        raise CraftRefused(f"Not enough materials in {shop.storage} storage and the carried bags.")
    from_storage, from_carried = split

    ready_at = datetime.now(timezone.utc) + timedelta(seconds=_craft_chain_duration_seconds(steps, character))
    top = steps[-1]
    active_craft: Dict = {
        "familyId": family_id,
        "tier": tier,
        "count": top["count"],
        "readyAt": ready_at.isoformat(),
        "takes": top["takes"],
        "borrowedInstances": top["borrowedInstances"],
        "chain": steps[:-1],  # the intermediate steps, run first when the craft is collected
        "storage": shop.storage,  # where the output and the tools borrowed from there go back
    }

    # Borrowed tools move to "crafting"; one from the storage joins gear.items.
    borrowed_ids = {b["instanceId"] for b in borrowed}
    items = [
        {**i, "location": "crafting", "slotRef": []} if i["instanceId"] in borrowed_ids else i
        for i in character["gear"]["items"]
    ]
    from_storage_items = [i for i in shop.storage_items if i["instanceId"] in borrowed_ids]
    items += [{**i, "location": "crafting", "slotRef": []} for i in from_storage_items]

    set_ops: Dict = {
        "crafting.activeCraft": active_craft,
        "gear.items": items,
        **_profession_xp_grant_set_ops(character, _chain_xp(character, steps)),
    }
    for bucket, taken in from_carried.items():
        left = {i: n - taken.get(i, 0) for i, n in shop.carried[bucket].items()}
        set_ops[f"gear.itemBalances.{bucket}"] = {i: n for i, n in left.items() if n > 0}
    update: Dict = {"$set": set_ops}
    if takes:
        update["$inc"] = {f"crafting.itemBalances.{i}": n for i, n in takes.items()}
    await db.characters.update_one({"address": address, "id": character_id}, update)
    await _pull_storage_items(db, shop.storage, address, character_id, [i["instanceId"] for i in from_storage_items])
    await _inc_storage_balances(db, shop.storage, address, character_id, {i: -n for i, n in from_storage.items()})
    await _add_pc_status(db, address, character_id, "crafting")
    await _set_pc_timer(db, address, character_id, "craftingReadyAt", ready_at.isoformat())
    await _update_pc_active_craft(db, address, character_id, active_craft)
    return BUILD_PLAYER


def _craft_return_storage(character: dict) -> str:
    """Where a craft's output and the tools it borrowed from storage go back:
    the storage it was started from (activeCraft.storage) - home once a camp
    craft outlived its adventure (the camp is gone)."""
    storage = character["crafting"]["activeCraft"]["storage"]
    if storage == "camp" and not (character.get("availability") or {}).get("inAdventure", False):
        return "home"
    return storage


def _release(items: List[dict], borrowed: List[dict], storage: str) -> tuple[List[dict], List[dict]]:
    """The character's gear.items with the tools a craft step borrowed given
    back, and those going back to `storage`. Each loses its `wear` (0 or 1
    condition level, rolled when the craft started), down to broken, where
    it stays as a wreck (item_condition.lowest). A tool borrowed
    from the home or camp storage goes back to `storage` (_craft_return_storage),
    a worn or carried one to its place and slots."""
    by_id = {b["instanceId"]: b for b in borrowed}
    kept: List[dict] = []
    returned: List[dict] = []
    for item in items:
        b = by_id.get(item["instanceId"])
        if b is None or item.get("location") != "crafting":
            kept.append(item)
            continue
        quality = max(item["quality"] - b["wear"], item_condition.lowest(item["familyId"]))
        if quality <= 0:
            continue
        if b["source"] in STORAGE_COLLECTIONS:
            returned.append({**item, "quality": quality, "location": storage, "slotRef": []})
        else:
            kept.append({**item, "quality": quality, "location": b["source"], "slotRef": b.get("slotRef") or []})
    return kept, returned


@_in_transaction
async def finish_craft(address: str, character_id: str) -> Optional[Player]:
    """
    Collects a craft once its timer has run out: its steps run in order
    (start_craft's activeCraft - the `chain`, then the requested item). Each
    uses up what start_craft staged for it (its `takes`, from
    crafting.itemBalances), gives back the tools it borrowed (_release) and
    earns its assembly-bonus XP (_assembly_bonus_xp, for the prime profession -
    prof1 until one is picked); an intermediate's output goes into
    crafting.itemBalances for the next step, the requested item into the
    storage the craft returns to (_craft_return_storage) - a tracked family as
    one new instance per unit, anything else as a stacked count - and a fresh
    dish is eaten instead (backend.food). The character is free again and its
    healing clock restarts (backend.condition). One transaction: all of it
    lands, or nothing does.

    None if there is no craft, its timer hasn't run out, or what a step uses up
    is no longer staged.
    """
    db = get_database()
    character = await db.characters.find_one({"address": address, "id": character_id})
    if character is None:
        return None
    active = (character.get("crafting") or {}).get("activeCraft")
    if active is None or datetime.fromisoformat(active["readyAt"]) > datetime.now(timezone.utc):
        return None
    storage = _craft_return_storage(character)

    staged = dict(character["crafting"].get("itemBalances") or {})
    items = character["gear"]["items"]
    returned: List[dict] = []
    bonus = 0
    for step in [*(active.get("chain") or []), active]:
        recipe, output_row, _ = _validate_recipe(step["familyId"], step["tier"])
        for concrete_id, qty in step["takes"].items():
            if staged.get(concrete_id, 0) < qty:
                return None
            staged[concrete_id] -= qty
        items, back = _release(items, step["borrowedInstances"], storage)
        returned += back
        bonus += _assembly_bonus_xp(recipe, step["familyId"], step["tier"], step["count"], character)
        if step is not active:
            staged[output_row["id"]] = staged.get(output_row["id"], 0) + step["count"]

    prime = (character.get("profession") or {}).get("prime")
    exp_key = {"prof1": "exp1", "prof2": "exp2", "prof3": "exp3"}.get(prime, "exp1")
    family_id, count = active["familyId"], active["count"]
    output_id = _validate_recipe(family_id, active["tier"])[1]["id"]
    out_items: List[dict] = []
    out_balances: Dict[str, int] = {}
    if not food.is_fresh(family_id):  # a fresh dish is eaten, never stored
        if _is_tracked_item(output_id):
            out_items = [_new_instance(output_id, storage) for _ in range(count)]
        else:
            out_balances = {output_id: count}

    result = await db.characters.update_one(
        {"address": address, "id": character_id, "crafting.activeCraft.readyAt": active["readyAt"]},
        {
            "$set": {
                "gear.items": items,
                "crafting.itemBalances": {i: n for i, n in staged.items() if n > 0},
                **_profession_xp_grant_set_ops(character, {exp_key: bonus} if bonus else {}),
            },
            "$unset": {"crafting.activeCraft": ""},
        },
    )
    if result.modified_count == 0:
        return None
    await _push_storage_items(db, storage, address, character_id, returned + out_items)
    await _inc_storage_balances(db, storage, address, character_id, out_balances)
    await _remove_pc_status(db, address, character_id, "crafting")
    await _set_pc_timer(db, address, character_id, "craftingReadyAt", None)
    await _update_pc_active_craft(db, address, character_id, None)
    if food.is_fresh(family_id):
        await food.eat_fresh(address, character_id, family_id, output_id)
    await condition.resume_healing(address, character_id)
    return BUILD_PLAYER
