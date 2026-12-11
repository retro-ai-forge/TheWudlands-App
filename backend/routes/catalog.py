"""Read-only catalogs: trappings, blueprints, resources, tools and items.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from backend import food
from backend.crafting import _RECIPES_BY_FAMILY
from backend.players import _is_tracked_item
from backend import items_catalog
from backend.resources_catalog import resolve_trapping_options
from backend.craft_catalog import (
    blueprint_source,
    category_blueprint_summary,
    profession_blueprint_summary,
    resolve_blueprint_trapping_options,
)

from backend.routes.deps import get_current_address

router = APIRouter(prefix="/api/auth", tags=["catalog"])


class TrappingsItemResponse(BaseModel):
    """One resource item selectable on the Trappings step."""

    id: str = Field(..., description="Resource id")
    name: str = Field(..., description="Resource display name")
    familyId: str = Field(..., description="Resource family id")
    tier: int = Field(..., description="Resource tier")
    icon: str = Field("", description="Icon image path")
    description: str = Field("", description="Flavour description")
    kind: str = Field("", description="Blueprints only: 'tool' or 'item' - what it unlocks")
    own: bool = Field(False, description="Blueprints only: one of the chosen professions makes it (its trade) rather than only using it")
    station: List[str] = Field(
        default_factory=list,
        description="Blueprints only: the station(s) its item is crafted at (any one of them) - empty when it needs none",
    )
    partStations: List[List[str]] = Field(
        default_factory=list,
        description="Blueprints only: the stations its parts (the processed ingredients crafted along the way) need, "
        "each entry one requirement as its alternatives - e.g. [['furnace'], ['stone_axe', 'axe']] for a sword",
    )


class TrappingsBlueprintPoolResponse(BaseModel):
    """One blueprintPoolsByProfessionCount rule, paired with the blueprint
    items it makes eligible for the character's chosen professions."""

    source: str = Field(..., description="'profession' - the chosen professions' own and offered blueprints")
    tier: int = Field(..., description="Blueprint tier this rule draws from")
    count: int = Field(..., description="How many distinct blueprints the player may pick from this pool")
    items: List[TrappingsItemResponse]


class TrappingsOptionsResponse(BaseModel):
    """What a character may pick from on the Trappings step, derived from
    their chosen professions: a spendable unit pool per unlocked tier, the
    resource items available at those tiers, and the tool/item blueprint
    pools they may pick from."""

    tierPools: Dict[int, int] = Field(..., description="Total spendable units per tier")
    items: List[TrappingsItemResponse]
    blueprintPools: List[TrappingsBlueprintPoolResponse] = Field(default_factory=list)


class BlueprintCategoryItemResponse(BaseModel):
    """One blueprint item, as listed under its family in the category summary."""

    id: str
    name: str
    tier: int


class BlueprintCategoryFamilyResponse(BaseModel):
    """One blueprint family's tier 1-3 items, within a profession category."""

    familyId: str
    name: str = Field(
        ..., description="Family-level display name - no such name exists in the data, so this is the lowest tier's own flavor name with the 'Blueprint: ' prefix stripped"
    )
    kind: str = Field(..., description="'tool' | 'weapon' | 'armor' | 'shield' | 'food'")
    owners: List[str] = Field(default_factory=list, description="Profession ids of this category whose trade it is")
    items: List[BlueprintCategoryItemResponse]


class BlueprintCategoryResponse(BaseModel):
    """The blueprint families one profession category's professions own - may be empty."""

    category: str
    families: List[BlueprintCategoryFamilyResponse]


class ResourceItemResponse(BaseModel):
    """A single resource item with its tier and family information."""

    id: str
    name: str
    familyId: str
    tier: int
    resourceFamily: str = Field(..., description="The resource family (ore, wood, stone, etc.)")
    category: str = Field(..., description="'raw' | 'processed' - derived from the entry's kind tuple")
    icon: Optional[str] = Field(None, description="Real per-unit art, when this family has any (e.g. oil, arrow, bolt)")
    description: str = Field("", description="In-game flavor text for this resource")


class ToolItemResponse(BaseModel):
    """A single tool item with its tier and family information."""

    id: str
    name: str
    familyId: str
    tier: int
    kind: List[str]
    icon: str = Field("", description="Per-tier art path, or empty if this family/tier has none yet")
    sizeClass: str = Field("tiny", description="Family-level backpack slot-cost bucket")
    stackSize: int = Field(1, description="Family-level stack size (1 = never stacked)")
    description: str = Field("", description="Per-tier flavor text")
    equipSlots: List[List[str]] = Field(default_factory=list, description="Alternative equip slot groups")
    backpackable: bool = Field(False, description="Whether this item can be moved to a backpack")


class ItemCatalogEntryResponse(BaseModel):
    """One concrete tiered id belonging to an item-inventory-properties.json
    family - lets the UI recognize an id as "really an item" (for display
    grouping/tier info) regardless of which bucket it's actually stored in
    (items/itemBalances for most families, resources for ammo)."""

    id: str
    name: str
    familyId: str
    tier: int
    kind: List[str]
    armorClass: Optional[int] = Field(None, description="Base armor class for this material (armor/shield only)")
    icon: str = Field("", description="Per-tier art path, or empty if this family/tier has none yet")
    stackSize: int = Field(1, description="Family-level stack size - 1 means never stack, no owned-count badge")
    description: str = Field("", description="Per-tier flavor text, or empty if this family/tier has none yet")
    sizeClass: str = Field("tiny", description="Family-level backpack slot-cost bucket")
    equipSlots: List[List[str]] = Field(
        default_factory=list, description="Family-level - alternative full slot-groups valid for one equip action"
    )
    backpackable: bool = Field(True, description="Family-level - whether a move-to-backpack action applies at all")
    gatheringBonuses: List[str] = Field(
        default_factory=list, description="Raw materials this family grants a foraging/gathering bonus for"
    )
    foodKind: str = Field("", description="Food only: 'ration' | 'preserved' | 'fresh' (backend.food), else empty")
    feeds: str = Field("", description="Food only: the group it heals - 'body' | 'soul' - empty for rations")
    capacitySlots: int = Field(0, description="Per-tier slot capacity of a backpack/saddlepack/cart, 0 otherwise")
    carryCapacity: int = Field(0, description="Per-tier mount/companion carry capacity (slot-weight limit), 0 otherwise")
    size: str = Field("", description="Per-tier creature size (Medium/Heavy/Huge/Colossal) for mounts, empty otherwise")
    tracked: bool = Field(False, description="Condition-tracked (one instance per piece, has a condition) - never a stacked count")


def _recipe_tools(recipe: dict) -> List[str]:
    tool = recipe.get("tool")
    return [tool] if isinstance(tool, str) else list(tool or [])


def _blueprint_station(blueprint_family_id: str) -> List[str]:
    """The station(s) the item a blueprint unlocks is crafted at - its recipe's
    tool (one, or a list of alternatives), [] when it needs none. Every
    blueprint_X gates exactly the recipe X (tests/test_craft_catalog.py)."""
    return _recipe_tools(_RECIPES_BY_FAMILY.get(blueprint_family_id.removeprefix("blueprint_")) or {})


def _blueprint_part_stations(blueprint_family_id: str) -> List[List[str]]:
    """The stations the parts of a blueprint's item need - every "processed"
    ingredient crafted along the way (the first option the crafter would
    use), recursively - in chain order, without repeats or the item's own
    station. An anvil is assembled by hand, but its metal bar needs a
    furnace: [["furnace"]]."""
    top = _blueprint_station(blueprint_family_id)
    found: List[List[str]] = []

    def walk(family_id: str, seen: frozenset) -> None:
        recipe = _RECIPES_BY_FAMILY.get(family_id)
        if recipe is None or family_id in seen:
            return
        for ingredient in recipe["ingredients"]:
            option = next((o for o in ingredient.get("alternatives") or [ingredient] if o.get("consumed", True)), None)
            if option is None or option["category"] != "processed":
                continue
            part = _RECIPES_BY_FAMILY.get(option["familyId"]) or {}
            tools = _recipe_tools(part)
            if tools and tools != top and tools not in found:
                found.append(tools)
            walk(option["familyId"], seen | {family_id})

    walk(blueprint_family_id.removeprefix("blueprint_"), frozenset())
    return found


@router.get("/me/trappings-options", response_model=TrappingsOptionsResponse)
async def get_trappings_options(
    profession1: str = "none",
    profession2: str = "none",
    profession3: str = "none",
    address: str = Depends(get_current_address),
):
    """
    What a character with these (1-3) professions may pick from on the Soul
    Creation wizard's Trappings step, before the player commits. Single
    source of truth also used server-side to validate POST /me/characters'
    selectedResources, so the picker a player sees can never drift from
    what's actually allowed.
    """
    try:
        options = resolve_trapping_options([profession1, profession2, profession3])
        blueprint_options = resolve_blueprint_trapping_options([profession1, profession2, profession3])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return TrappingsOptionsResponse(
        tierPools=options.tier_pools,
        items=[
            TrappingsItemResponse(
                id=item.id, name=item.name, familyId=item.family_id, tier=item.tier,
                icon=item.icon, description=item.description,
            )
            for item in options.items
        ],
        blueprintPools=[
            TrappingsBlueprintPoolResponse(
                source=pool.rule.source,
                tier=pool.rule.tier,
                count=pool.rule.count,
                items=[
                    TrappingsItemResponse(id=item.id, name=item.name, familyId=item.family_id, tier=item.tier,
                                          kind=blueprint_source(item.family_id) or "",
                                          own=item.family_id in pool.own_families,
                                          station=_blueprint_station(item.family_id),
                                          partStations=_blueprint_part_stations(item.family_id))
                    for item in pool.items
                ],
            )
            for pool in blueprint_options.pools
        ],
    )


@router.get("/blueprint-categories", response_model=List[BlueprintCategoryResponse])
async def get_blueprint_categories():
    """
    Lore/reference data: every profession category's tool and item blueprint
    families (tiers 1-6), grouped by category. Powers the "Blueprints"
    accordion on the /characters lore page and blueprint tier info on character
    preview - unlike /me/trappings-options, this isn't scoped to any character's
    chosen professions, so it needs no auth.
    """
    return [
        BlueprintCategoryResponse(
            category=entry["category"],
            families=[
                BlueprintCategoryFamilyResponse(
                    familyId=family["familyId"],
                    name=family["name"],
                    kind=family["kind"],
                    owners=family["owners"],
                    items=[BlueprintCategoryItemResponse(**item) for item in family["items"]],
                )
                for family in entry["families"]
            ],
        )
        for entry in category_blueprint_summary(max_tier=6)
    ]


@router.get("/profession-blueprints")
async def get_profession_blueprints():
    """
    Lore/reference data: every blueprint each profession can start with (its
    own and offered lists in data/profession-blueprints.json), with each
    blueprint family's name, kind and tier names. Powers the "Blueprints"
    section of the /characters page. No auth needed.
    """
    return profession_blueprint_summary()


@router.get("/resource-catalog", response_model=List[ResourceItemResponse])
async def get_resource_catalog():
    """
    Reference data: all resource items (raw + processed) with their tier and family information.
    Powers tier indicators and grouping in the inventory resource list.
    """
    return [
        ResourceItemResponse(
            id=entry.id,
            name=entry.name,
            familyId=entry.family_id,
            tier=entry.tier,
            resourceFamily=entry.family_id,
            category="raw" if "raw_resource" in entry.kind else "processed",
            icon=entry.icon or None,
            description=entry.description,
        )
        for entry in items_catalog.ITEM_CATALOG_ENTRIES
        if "raw_resource" in entry.kind or "processed" in entry.kind
    ]


@router.get("/tool-catalog", response_model=List[ToolItemResponse])
async def get_tool_catalog():
    """
    Reference data: all tool items with their tier and family information.
    Powers tier indicators in the inventory tools list.
    """
    return [
        ToolItemResponse(
            id=entry.id, name=entry.name, familyId=entry.family_id, tier=entry.tier,
            kind=list(entry.kind), icon=entry.icon, sizeClass=entry.size_class, stackSize=entry.stack_size,
            description=entry.description, equipSlots=[list(group) for group in entry.equip_slots], backpackable=entry.backpackable,
        )
        for entry in items_catalog.ITEM_CATALOG_ENTRIES
        if "tool" in entry.kind
    ]


@router.get("/item-catalog", response_model=List[ItemCatalogEntryResponse])
async def get_item_catalog():
    """
    Reference data: every concrete tiered id belonging to an
    item-inventory-properties.json family (all 118 - weapons, armor,
    tools, ammo, misc trinkets, food, potions, adventuring gear), with its
    tier/kind/icon - see items_catalog._load_item_catalog_entries.
    """
    return [
        ItemCatalogEntryResponse(
            id=e.id, name=e.name, familyId=e.family_id, tier=e.tier, kind=list(e.kind),
            armorClass=e.armor_class, icon=e.icon, stackSize=e.stack_size, description=e.description, sizeClass=e.size_class,
            equipSlots=[list(group) for group in e.equip_slots], backpackable=e.backpackable,
            gatheringBonuses=list(e.gathering_bonuses), capacitySlots=e.capacity_slots, carryCapacity=e.carry_capacity,
            size=e.size, foodKind=food.kind_of(e.family_id) or "", feeds=food.feeds(e.family_id) or "",
            tracked=_is_tracked_item(e.id),
        )
        for e in items_catalog.ITEM_CATALOG_ENTRIES
    ]
