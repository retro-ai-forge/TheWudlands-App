"""
Regenerate public/craft/recipe-viewer.html from
public/craft/recipe-viewer.template.html and the current backend/data/*.json
catalogs + craft-recipes.json.

Run this after editing craft-recipes.json or any base-*.json catalog file so
the viewer reflects the latest data:

    python3 public/craft/build-recipe-viewer.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "backend" / "data"
TEMPLATE = Path(__file__).resolve().parent / "recipe-viewer.template.html"
OUTPUT = Path(__file__).resolve().parent / "recipe-viewer.html"

CATALOG_FILES = {
    "raw": "base-resources.json",
    "processed": "base-processed.json",
    "tool": "base-tools.json",
    "armor": "base-items-armor.json",
    "shield": "base-items-shield.json",
    "weapon": "base-items-weapon.json",
    "food": "base-items-food.json",
    "potion": "base-items-potion.json",
    "adventuring_gear": "base-items-adventuring-gear.json",
    "essentials": "base-items-essentials.json",
    "companion": "base-items-companion.json",
    "mount": "base-items-mount.json",
    "rune": "base-items-rune.json",
    "tome": "base-items-tome.json",
    "loot": "base-items-loot.json",
    "blueprint": "base-blueprint.json",
}
# Loot is listed only where a recipe uses it (the coins, smelted into ingots):
# the rest is never crafted nor an ingredient, and would only crowd the list.
LOOT_ONLY_AS_INGREDIENT = "loot"


def _load_gathering_bonuses_by_item() -> dict[str, list[str]]:
    # Mirrors backend.items_catalog._load_gathering_bonuses_by_item -
    # gathering-bonuses-raw-material.json is keyed the other way around (raw
    # material -> which item families help gather it), inverted here into
    # item family -> which raw materials it helps gather, the direction the
    # popup actually needs.
    data = json.loads((DATA_DIR / "gathering-bonuses-raw-material.json").read_text())
    by_item: dict[str, list[str]] = {}
    for raw_material, info in data.items():
        for item_family in info.get("gatheringItems", []):
            by_item.setdefault(item_family, []).append(raw_material)
    return by_item


def _load_rune_lines() -> dict[str, list[str]]:
    # The "Rune place" and "Helps with" lines of each rune family, from the
    # rune lists in skill-checks.json - the same words as app/lib/runes.ts.
    checks = json.loads((DATA_DIR / "skill-checks.json").read_text())
    lines: dict[str, list[str]] = {}
    for rune in checks["runes"] + checks["generalRunes"] + checks["scratchedRunes"]:
        place = f"Rune place: {rune['name']}" if "place" in rune else "Rune place: any"
        lines[rune["id"]] = [place, "Helps with: " + ", ".join(s.replace("_", " ") for s in rune["skills"])]
    return lines


def build_families() -> dict:
    # familyId -> its full item-inventory-properties.json row - the same
    # equip/instance-tracking reference data backend.items_catalog loads.
    # needsItemDefinition (true for every tool and station: stone_axe, dagger,
    # anvil, furnace...) goes with the ">= recipe tier" minimum the viewer's
    # ownsFamily applies, as backend.crafting._resolve_tool_for_craft does.
    # The rest (sizeClass/stackSize/
    # equipSlots/twoHanded/backpackable/gatheringBonuses) is
    # embedded as each family's "props" below, feeding the item-detail
    # popup opened by clicking the root row of the Recipe Tree - every
    # family with a props entry gets that popup (every craftable item has
    # one: final items, processed materials, tools and crafting stations).
    props_by_family: dict[str, dict] = {
        row["familyId"]: row
        for row in json.loads((DATA_DIR / "item-inventory-properties.json").read_text())
    }
    gathering_by_item = _load_gathering_bonuses_by_item()
    rune_lines = _load_rune_lines()

    families: dict[str, dict] = {}
    used_as_ingredient = {
        option["familyId"]
        for recipe in json.loads((DATA_DIR / "craft-recipes.json").read_text())
        for ingredient in recipe["ingredients"]
        for option in ingredient.get("alternatives", [ingredient])
    }
    for category, filename in CATALOG_FILES.items():
        items = json.loads((DATA_DIR / filename).read_text())
        if category == LOOT_ONLY_AS_INGREDIENT:
            items = [item for item in items if item["familyId"] in used_as_ingredient]
        by_family: dict[str, list[dict]] = {}
        for item in items:
            by_family.setdefault(item["familyId"], []).append(item)
        for family_id, family_items in by_family.items():
            family_items = sorted(family_items, key=lambda x: x["tier"])
            props = props_by_family.get(family_id)
            family: dict = {
                "category": category,
                "name": family_items[0]["name"],
                "needsItemDefinition": props.get("needsItemDefinition", False) if props else False,
                "tiers": [
                    {
                        "tier": it["tier"],
                        "name": it["name"],
                        "id": it["id"],
                        "description": it.get("description"),
                        "icon": it.get("icon"),
                        # Backpack/saddlepack/cart tiers only - popup's "Capacity: N slots".
                        **({"capacitySlots": it["capacitySlots"]} if "capacitySlots" in it else {}),
                    }
                    for it in family_items
                ],
            }
            if props:
                family["props"] = {
                    "sizeClass": props.get("sizeClass"),
                    "stackSize": props.get("stackSize", 1),
                    "equipSlots": props.get("equipSlots", []),
                    "twoHanded": props.get("twoHanded", False),
                    "backpackable": props.get("backpackable", False),
                    "gatheringBonuses": gathering_by_item.get(family_id, []),
                    "armorClass": props.get("armorClass"),
                    **({"runeLines": rune_lines[family_id]} if family_id in rune_lines else {}),
                }
            families[family_id] = family
    return families


def build_recipes() -> dict:
    recipes = json.loads((DATA_DIR / "craft-recipes.json").read_text())
    return {r["familyId"]: r for r in recipes}


def build_burn_hours() -> dict:
    # Hours one unit of a light burns, by family and tier (the "_" keys are
    # comments) - shown in the item popup, same numbers foraging uses.
    burn = json.loads((DATA_DIR / "light-source-burn-hours.json").read_text())
    return {k: v for k, v in burn.items() if not k.startswith("_")}


def main() -> None:
    data = {"families": build_families(), "recipes": build_recipes(), "burnHours": build_burn_hours()}
    template = TEMPLATE.read_text()
    output = template.replace("__DATA__", json.dumps(data))
    OUTPUT.write_text(output)
    print(f"Wrote {OUTPUT} ({len(data['families'])} families, {len(data['recipes'])} recipes)")


if __name__ == "__main__":
    main()
