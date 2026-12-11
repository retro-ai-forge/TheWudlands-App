"""
Every armor piece has its own blueprint (blueprint_metal_head_armor, ...),
and no blueprint covers a whole set any more.
"""

import json
from pathlib import Path

from backend import craft_catalog, items_catalog

ROOT = Path(__file__).resolve().parent.parent
PIECES = ("head_armor", "chest_armor", "leg_armor")
RECIPES = json.loads((ROOT / "backend" / "data" / "craft-recipes.json").read_text())


def _armor_recipes():
    return [r for r in RECIPES if r["familyId"].endswith(PIECES)]


def test_each_armor_piece_needs_its_own_blueprint():
    pieces = _armor_recipes()
    assert len(pieces) == 24
    for recipe in pieces:
        assert recipe["blueprintFamilyId"] == f"blueprint_{recipe['familyId']}"
    # No two recipes share an armor blueprint.
    families = [r["blueprintFamilyId"] for r in pieces]
    assert len(families) == len(set(families))


def test_piece_blueprints_exist_for_every_tier_named_after_the_piece():
    by_id = {item.id: item for item in craft_catalog.BLUEPRINT_ITEMS}
    for recipe in _armor_recipes():
        family = recipe["familyId"]
        for tier in range(1, 7):
            blueprint = by_id[f"blueprint_{family}_{tier}"]
            assert blueprint.family_id == f"blueprint_{family}" and blueprint.tier == tier
            assert blueprint.name == "Blueprint: " + items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[f"{family}_{tier}"].name
    # The old set blueprints are gone.
    for armor in ("cloth", "leather", "chainmail", "iron", "ebony", "chitin", "meteoric_iron", "darksteel"):
        assert not any(b.family_id == f"blueprint_{armor}" for b in craft_catalog.BLUEPRINT_ITEMS)


def test_creation_offers_each_piece_separately():
    pools = craft_catalog.resolve_blueprint_trapping_options(["armorer"]).pools
    items = {i.id for p in pools for i in p.items}
    assert {"blueprint_metal_head_armor_1", "blueprint_metal_chest_armor_1", "blueprint_metal_leg_armor_1"} <= items
