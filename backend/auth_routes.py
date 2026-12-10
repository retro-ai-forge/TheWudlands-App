"""
FastAPI authentication routes for Polkadot wallet signing.

Provides:
- POST /api/auth/challenge - Generate challenge message to sign
- POST /api/auth/verify - Verify signed message and create session
- GET /api/auth/me - Get current authenticated user
- POST /api/auth/logout - Clear session
"""

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response, Depends, UploadFile, File, Form
from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Optional
import asyncio
import hashlib
import json
import logging
import os
import secrets
import time
from pathlib import Path
from pymongo.errors import DuplicateKeyError, PyMongoError
from backend.auth import (
    validate_auth_message,
    create_session,
    verify_session_token,
    clear_session,
    AuthenticationError,
)
from backend.active_players import (
    count_online,
    mark_active,
    remove_active_player,
)
from backend.character import AttributeStats, Character, PortraitArea, ProfStats
from backend.db import get_database, run_in_transaction
from backend import adventures, character_creation, character_names, food, foraging, gifts, key_accounts, market, sky, story_genres, tutorials
from backend.players import (
    _RECIPES_BY_FAMILY,
    _is_tracked_item,
    get_character_home,
    get_character_camp,
    get_player_characters,
    get_player_vault,
    add_character,
    check_in_item_balance,
    check_in_item_instance,
    check_out_item_balance,
    check_out_item_balance_to_backpack,
    check_out_item_balance_to_cart,
    check_out_item_balance_to_saddlepack,
    check_out_item_instance,
    delete_character,
    destroy_character_item_balance,
    destroy_character_item_instance,
    destroy_item_balance,
    destroy_item_instance,
    equip_item,
    equip_item_from_pool,
    finish_craft,
    get_character_previews,
    get_character_summaries,
    get_or_create_player,
    get_single_character,
    get_player,
    grant_home_starter_kit,
    move_all_storage_to_backpack,
    move_all_storage_to_bags,
    preview_home_salvage,
    salvage_home,
    bulk_move_vault,
    set_in_adventure,
    set_prime_profession,
    set_resting,
    CraftRefused,
    start_craft,
    unequip_item,
    check_in_item_balance_from_cart,
    update_character_portrait,
    # Generic storage/container move functions
    move_storage_item_to_container,
    move_container_item_to_storage,
    move_container_item,
    load_balance_from_storage,
    unload_balance_to_storage,
    move_container_balance,
    bulk_move_storage,
    destroy_all_storage,
)
from backend import items_catalog
from backend.balances import log_login_balances
from backend.resources_catalog import resolve_trapping_options
from backend.craft_catalog import (
    blueprint_source,
    category_blueprint_summary,
    profession_blueprint_summary,
    resolve_blueprint_trapping_options,
)
from backend.soul_slots import (
    SOUL_SLOTS,
    STAR_SLOT_NUMBERS,
    TOKEN_SLOT_NUMBERS,
    get_stored_slots,
    has_claimed_starter_kit,
    mark_starter_kit_claimed,
    resolve_fast_slots,
    resolve_star_slots,
    unlocked_slot_numbers,
)

router = APIRouter(prefix="/api/auth", tags=["authentication"])
player_router = APIRouter(prefix="/api/auth", tags=["player"])
statistics_router = APIRouter(prefix="/api/auth", tags=["statistics"])

# Challenge cache for replay protection
_challenge_cache: dict[str, float] = {}
CHALLENGE_EXPIRY = 5 * 60  # 5 minutes

# Must match MessageValidator.EXPECTED_DOMAIN in auth.py
DOMAIN = "thewudlands.eu"
SESSION_DURATION = "72 hours"  # Must match MessageValidator.EXPECTED_SESSION_DURATION


# Request/Response Models
class ChallengeRequest(BaseModel):
    """Request for authentication challenge."""
    address: str = Field(..., description="Polkadot SS58 address")


class ChallengeResponse(BaseModel):
    """Challenge response with message to sign."""
    message: str = Field(..., description="Message to sign with wallet")
    nonce: str = Field(..., description="Unique nonce for replay protection")


class SignedAuthMessageRequest(BaseModel):
    """Signed authentication message from client."""

    address: str = Field(..., description="Polkadot SS58 address")
    message: str = Field(..., description="Original message that was signed")
    signature: str = Field(..., description="Hex signature (0x-prefixed)")
    nonce: str = Field(..., description="Unique nonce from challenge")
    # Optional client metadata; not used during verification (the authoritative
    # timestamp lives inside the signed message itself).
    timestamp: Optional[int] = Field(None, description="Message timestamp (milliseconds)")
    sessionExpiresAt: Optional[int] = Field(None, description="Session expiry (milliseconds)")
    keyAccount: bool = Field(
        False,
        description="Signed with a login key made in the browser, not a wallet (backend.key_accounts)",
    )


class AuthSessionResponse(BaseModel):
    """Session response after successful authentication."""

    token: str = Field(..., description="Auth token for subsequent requests")
    address: str = Field(..., description="Authenticated wallet address")
    expiresAt: str = Field(..., description="Session expiry ISO 8601 timestamp")
    sessionDurationHours: int = Field(..., description="Session duration in hours")


class UserInfoResponse(BaseModel):
    """Current authenticated user info."""

    address: str = Field(..., description="Wallet address")
    expiresAt: str = Field(..., description="Session expiry time")
    keyAccount: Optional[Dict[str, Any]] = Field(
        None,
        description="For an account started with a login key: since, hasWallet, deleteAfterDaysAway "
        "(backend.key_accounts.key_account_info); null for a wallet account",
    )


class LogoutResponse(BaseModel):
    """Logout response."""

    message: str = Field(..., description="Confirmation message")


class ActivePlayerCountResponse(BaseModel):
    """Count of players online (an authenticated request in the last 15 minutes)."""

    count: int = Field(..., description="Number of players online")


class AdventurePointerResponse(BaseModel):
    """A character's back-pointer to the adventure session it is playing in."""

    sessionId: str = Field(..., description="adventure_sessions id, shared by the whole party")
    storyId: str = Field(..., description="The story being played")
    title: str = Field(..., description="The story's title, for display")


class CharacterAvailabilityResponse(BaseModel):
    """Availability stats: name, ready timer, adventure flag"""

    name: str = Field(..., description="Display availability info")
    timeRdy: str = Field(..., description="Timestamp (ISO 8601) when free or ready")
    inAdventure: bool = Field(
        False,
        description="Player-toggled - whether this character is currently out on an adventure, away from the shared vault. Changes where unequip_item sends a freed item.",
    )
    adventure: Optional[AdventurePointerResponse] = Field(
        None,
        description="The running adventure this character is in, or null. Every party member of the same run carries the same sessionId; the frontend opens the run through it.",
    )


class CharacterClassResponse(BaseModel):
    """Class stats: class type and level."""

    class1: str = Field(..., description="Class 1 type")
    lvl1: int = Field(..., description="Class 1 level")
    class2: str = Field(..., description="Class 2 type")
    lvl2: int = Field(..., description="Class 2 level")


class CharacterProfessionResponse(BaseModel):
    """Profession stats: profession type, level, and experience points."""

    prof1: str = Field(..., description="Profession 1 type")
    lvl1: int = Field(..., description="Profession 1 level")
    exp1: int = Field(default=0, description="Profession 1 experience points")
    prof2: str = Field(..., description="Profession 2 type")
    lvl2: int = Field(..., description="Profession 2 level")
    exp2: int = Field(default=0, description="Profession 2 experience points")
    prof3: str = Field(..., description="Profession 3 type")
    lvl3: int = Field(..., description="Profession 3 level")
    exp3: int = Field(default=0, description="Profession 3 experience points")
    prime: str = Field(
        default="none",
        description="Which slot ('prof1'|'prof2'|'prof3'|'none') is the prime profession - the sole slot that receives final-item assembly-bonus XP",
    )


class CharacterAttributeResponse(BaseModel):
    """Physical & Soul stats"""

    migh: int = Field(..., description="Might: raw strength, lifting, melee damage, forced doors, grapples")
    agil: int = Field(..., description="Agility: reflexes, dodging, stealth movement, initiative, finesse attacks")
    endu: int = Field(..., description="Endurance: HP scaling, poison/disease resistance, fatigue, long treks")
    prec: int = Field(..., description="Precision: aim and control: ranged accuracy, lockpicking, delicate tasks")
    will: int = Field(..., description="Will: mental toughness: resist fear/charm, concentration, oath/discipline")
    insi: int = Field(..., description="Insight: perception + intuition: spotting traps, reading intent, awareness")
    lore: int = Field(..., description="Lore: learned knowledge: arcana, history, alchemy, rituals, languages")
    pres: int = Field(..., description="Presence: charisma/aura: persuasion, intimidation, leadership, divine favor")


class PortraitPan(BaseModel):
    """Pan offset (pixels, at 1x zoom) applied to the source portrait image."""

    x: float = Field(..., description="Horizontal pan offset")
    y: float = Field(..., description="Vertical pan offset")


class PortraitAreaResponse(BaseModel):
    """
    A crop rectangle expressed as fractions (0-1) of the source portrait
    image's natural width/height, portable across any render size.
    """

    x: float = Field(..., description="Left edge, as a fraction of the image width")
    y: float = Field(..., description="Top edge, as a fraction of the image height")
    width: float = Field(..., description="Width, as a fraction of the image width")
    height: float = Field(..., description="Height, as a fraction of the image height")
    aspectRatio: Optional[float] = Field(
        None,
        description="The crop rectangle's true on-screen aspect ratio (width/height), captured "
        "directly from the editor's frame at save time - a display box should match this "
        "exactly rather than assuming a fixed shape or recomputing from x/y/width/height alone",
    )


class ItemInstanceResponse(BaseModel):
    """One individually-tracked item instance (needsItemDefinition:true family)."""

    instanceId: str
    itemId: str
    familyId: str
    quality: Optional[int] = None
    location: str = Field(
        ...,
        description=(
            "'backpack' | 'body' | 'soul' | 'pool' | 'crafting' | 'home' | 'saddlepack' | 'cart' - 'crafting' means "
            "this instance is currently borrowed for an in-progress craft (see activeCraft.borrowedInstances) "
            "and will return to wherever it came from once finish_craft releases it; 'home'/'saddlepack' mean "
            "it's still this character's own, uncapped, not counted against backpack capacity (see "
            "backend.players.unequip_item)"
        ),
    )
    slotRef: List[str] = Field(default_factory=list)
    createdAt: str
    quantity: Optional[int] = None


class CharacterCraftingResponse(BaseModel):
    """Temporary crafting-session staging area - populated by start_craft
    from the player's shared crafting/vault pools, drained by finish_craft."""

    itemBalances: Dict[str, int] = Field(default_factory=dict)
    activeCraft: Optional[dict] = Field(
        None,
        description=(
            "In-progress craft, if any - {familyId, tier, count, readyAt, toolTransferId, "
            "borrowedInstances: [{instanceId, source, slotRef}]}. One job at a time."
        ),
    )


class GearBalancesResponse(BaseModel):
    """A flat-count balance split by physical carry location."""

    home: Dict[str, int] = Field(default_factory=dict, description="Owned, not packed anywhere specific")
    backpack: Dict[str, int] = Field(default_factory=dict, description="Physically loaded into the backpack")
    saddlepack: Dict[str, int] = Field(default_factory=dict, description="Physically loaded into a mount's saddlepack")
    cart: Dict[str, int] = Field(default_factory=dict, description="Physically loaded into a cart")


class CharacterGearResponse(BaseModel):
    """Everything this character actually owns/carries for adventuring."""

    items: List[ItemInstanceResponse] = Field(
        default_factory=list,
        description="Item instances this character holds - backpacked or equipped (see location/slotRef)",
    )
    itemBalances: GearBalancesResponse = Field(default_factory=GearBalancesResponse)
    backpackSlotsUsed: int = Field(
        0, description="Computed (backend.items_catalog.backpack_slots_used) - total backpack slots currently occupied"
    )
    backpackCapacity: int = Field(
        0,
        description=(
            "Computed (backend.items_catalog.backpack_capacity) - this character's backpack slot ceiling, 0 with "
            "nothing to carry it in"
        ),
    )
    saddlepackSlotsUsed: int = Field(0, description="Total saddlepack slots currently occupied")
    saddlepackCapacity: int = Field(0, description="Saddlepack slot ceiling, 0 with nothing equipped")
    cartSlotsUsed: int = Field(0, description="Total cart slots currently occupied")
    cartCapacity: int = Field(0, description="Cart slot ceiling, 0 with nothing equipped")
    carryWeightUsed: int = Field(0, description="Total weight the character is personally carrying (body + backpack contents)")
    carryWeightCapacity: int = Field(0, description="Max carry weight from attributes: 10 + (might + endurance) // 3")
    bodyGearWeight: int = Field(0, description="Weight of body-worn gear only (no backpack contents)")
    encumbranceState: str = Field("normal", description="normal / encumbered / immobile")
    mountCarryWeightUsed: int = Field(0, description="Total slot-weight the mount is carrying (sub-slot gear + saddlepack contents)")
    mountCarryWeightCapacity: int = Field(0, description="Mount carry capacity, 0 if no mount equipped")
    mountGearWeight: int = Field(0, description="Weight of mount sub-slot gear only (no saddlepack contents)")


class PlayerVaultResponse(BaseModel):
    """Everything the character owns that isn't a raw/processed material and
    isn't soulbound to a specific character."""

    items: List[ItemInstanceResponse] = Field(
        default_factory=list, description="Unassigned item instances, always location:\"pool\""
    )
    itemBalances: Dict[str, int] = Field(default_factory=dict)


class CharacterResponse(BaseModel):
    """A single character belonging to a player."""

    id: str = Field(..., description="Stable character id")
    slotNumber: int = Field(..., description="Soul slot this character lives in")
    firstName: str = Field(..., description="Character's first name")
    lastName: str = Field(..., description="Character's last name")
    vitalStatus: List[str] = Field(..., description="Life state (alive/dead), then conditions such as soulless")
    age_month: int = Field(..., description="Character's age in months (canonical, human-equivalent)")
    gender: str = Field(..., description="Character's gender")
    raceGroup: str = Field(..., description="Character's race group")
    race: str = Field(..., description="Character's subrace")
    portraitUrl: str = Field(..., description="Character's portrait image URL")
    birthsign: str = Field(..., description="Character's chosen birth sign")
    portraitZoom: float = Field(1.0, description="Zoom applied to the source portrait when framed")
    portraitPan: PortraitPan = Field(
        default_factory=lambda: PortraitPan(x=0, y=0), description="Pan applied to the source portrait when framed"
    )
    portraitFrameArea: Optional[PortraitAreaResponse] = Field(
        None, description="Full-body crop, for future equipment-slot rendering"
    )
    portraitFaceArea: Optional[PortraitAreaResponse] = Field(
        None, description="Face-only crop, used for the soul slot preview"
    )
    availability: CharacterAvailabilityResponse
    classes: CharacterClassResponse
    profession: CharacterProfessionResponse
    attr: CharacterAttributeResponse
    crafting: CharacterCraftingResponse = Field(default_factory=CharacterCraftingResponse)
    foraging: Dict[str, Any] = Field(
        default_factory=dict,
        description="Foraging trip state - {activeForage: {...missionId, familyId, readyAt} | None, lastResult} (see backend.foraging)",
    )
    blueprints: List[str] = Field(
        default_factory=list,
        description="Blueprint ids this character has learned, chosen on the Trappings step - soulbound, never moves",
    )
    gear: CharacterGearResponse = Field(default_factory=CharacterGearResponse)
    equippedLight: Optional[dict] = Field(
        None, description="Which light source (if any) is currently lit and held - {family, tier, litAt, hand}"
    )
    completedStories: List[str] = Field(
        default_factory=list,
        description="storyIds of every adventure this character finished, with any ending (running away too)",
    )
    storyEndings: Dict[str, Dict[str, Any]] = Field(
        default_factory=dict,
        description="How the character ended each story the last time, by storyId: "
        "{ending: success|failure, ran: bool (ran away - always a failure), died: bool, at}",
    )
    attrNow: Optional[CharacterAttributeResponse] = Field(
        None,
        description="Current attribute values: attr (the maximum) minus temporary losses (backend.condition)",
    )
    attrLost: Dict[str, int] = Field(
        default_factory=dict,
        description="Temporary points lost per attribute, e.g. {'endu': 2}; heals 1 point per 20h free",
    )
    nextHealAt: Optional[str] = Field(
        None,
        description="When the next point heals (ISO), or null - nothing to heal, a drained group, or out foraging/crafting/adventuring",
    )
    stats: Dict[str, int] = Field(
        default_factory=lambda: {"adventureFinished": 0, "adventureRunAway": 0},
        description="Cumulative adventure outcome counters: adventureFinished, adventureRunAway",
    )
    legend: Dict[str, float] = Field(
        default_factory=dict,
        description="Your Legend reputation values, {name: 0-100} as floats, e.g. {'mercy': 12.25, 'cruelty': 0} (backend.legend)",
    )
    weeksUsed: int = Field(
        0,
        description="Adventure weeks used of the hero's 52 a year - only the admins' sky test buttons count them so far",
    )
    recentRuns: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="The hero's last 13 runs, oldest first: {result: success|alive|ran|died, at, test?} - only the admins' sky test buttons write them so far",
    )
    vault: PlayerVaultResponse = Field(
        default_factory=PlayerVaultResponse,
        description="This character's personal vault (items, itemBalances)",
    )


class PlayerDataResponse(BaseModel):
    """The authenticated player's permanent record and character roster.

    Unlike the active-players registry (which only tracks who's online and
    is evicted after 8 hours idle), this data is permanent - it survives
    logout and any amount of time between sessions.
    """

    address: str = Field(..., description="Wallet address")
    characters: List[CharacterResponse] = Field(
        default_factory=list, description="Characters belonging to this player"
    )


class CreateCharacterRequest(BaseModel):
    """Payload collected by the Soul Creation wizard's Trappings step."""

    slotNumber: int = Field(..., description="Soul slot clicked to start creation")
    firstName: str = Field(..., description="Character's first name")
    lastName: str = Field(..., description="Character's last name")
    age_month: int = Field(..., description="Character's age in months")
    gender: str = Field(..., description="Character's gender")
    raceGroup: str = Field(..., description="Character's race group")
    race: str = Field(..., description="Character's subrace")
    profession1: str = Field("none", description="Profession 1")
    profession2: str = Field("none", description="Profession 2")
    profession3: str = Field("none", description="Profession 3")
    portraitUrl: str = Field("", description="Character's portrait image URL")
    birthsign: str = Field("", description="Character's chosen birth sign")
    portraitZoom: float = Field(1.0, description="Zoom applied to the source portrait when framed")
    portraitPan: PortraitPan = Field(
        default_factory=lambda: PortraitPan(x=0, y=0), description="Pan applied to the source portrait when framed"
    )
    portraitFrameArea: Optional[PortraitAreaResponse] = Field(
        None, description="Full-body crop, for future equipment-slot rendering"
    )
    portraitFaceArea: Optional[PortraitAreaResponse] = Field(
        None, description="Face-only crop, used for the soul slot preview"
    )
    attr: CharacterAttributeResponse
    selectedResources: Dict[str, int] = Field(
        default_factory=dict,
        description="Resources chosen on the Trappings step, as resource id -> amount",
    )
    selectedBlueprints: List[str] = Field(
        default_factory=list,
        description="Blueprint ids chosen on the Trappings step",
    )


class UpdatePortraitRequest(BaseModel):
    """Payload from the standalone portrait editor (opened from the
    character preview page to re-frame an existing character's portrait)."""

    portraitUrl: str = Field("", description="Character's portrait image URL")
    portraitZoom: float = Field(1.0, description="Zoom applied to the source portrait when framed")
    portraitPan: PortraitPan = Field(
        default_factory=lambda: PortraitPan(x=0, y=0), description="Pan applied to the source portrait when framed"
    )
    portraitFrameArea: Optional[PortraitAreaResponse] = Field(
        None, description="Full-body crop, for future equipment-slot rendering"
    )
    portraitFaceArea: Optional[PortraitAreaResponse] = Field(
        None, description="Face-only crop, used for the soul slot preview"
    )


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


# Dependency: Extract and verify token from secure cookie
async def get_current_address(request: Request) -> str:
    """
    Extract and verify session token from secure cookie.

    Usage in route:
        @router.get("/protected")
        async def protected_route(address: str = Depends(get_current_address)):
            return {"message": f"Hello {address}"}

    Raises:
        HTTPException 401 if token is invalid or missing
    """
    token = request.cookies.get("session_token")

    if not token:
        raise HTTPException(status_code=401, detail="Missing session token")

    session = await verify_session_token(token)

    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    # Every authenticated request keeps the player counted as online
    # (throttled in mark_active, so this rarely touches the database).
    await _mark_active_quietly(session.address)

    return session.address


async def _mark_active_quietly(address: str, force: bool = False) -> None:
    """The online count is best effort: never fail a request over it."""
    try:
        await mark_active(address, force=force)
    except Exception as e:
        print(f"[active-players] mark_active failed for {address}: {type(e).__name__}: {e}")


# Routes
@router.post("/challenge", response_model=ChallengeResponse)
async def get_auth_challenge(payload: ChallengeRequest):
    """
    Generate an authentication challenge for the user to sign.
    
    This is the first step of the sign-in flow:
    1. Client requests a challenge for their wallet address
    2. Backend generates a unique message with nonce and timestamp
    3. Client signs this message with their wallet
    4. Client sends signature to /verify endpoint
    
    No blockchain transaction will be sent and no funds will be spent.
    This is an off-chain signature to prove wallet ownership.
    
    Args:
        payload: ChallengeRequest with wallet address
        
    Returns:
        ChallengeResponse with message to sign and nonce
    """
    # Accept any valid SS58 address regardless of network prefix. The frontend
    # encodes addresses in Polkadot format (prefix 0, starts with "1"), but
    # other prefixes (e.g. generic Substrate "5...") are equally valid.
    if not payload.address:
        raise HTTPException(status_code=400, detail="Invalid Polkadot address")
    try:
        from substrateinterface import Keypair as SubstrateKeypair

        SubstrateKeypair(ss58_address=payload.address)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid Polkadot address")
    
    # Clean up expired challenges
    now = time.time()
    expired = [n for n, ts in _challenge_cache.items() if now - ts > CHALLENGE_EXPIRY]
    for n in expired:
        del _challenge_cache[n]
    
    # Generate unique nonce
    nonce = secrets.token_hex(16)

    # Cache nonce for later verification
    _challenge_cache[nonce] = now

    # Build the message in the exact format the verifier expects
    # (see MessageValidator in auth.py). Timestamps are timezone-aware UTC
    # ISO-8601 so they compare cleanly against datetime.now(timezone.utc)
    # during verification.
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=5)

    message = (
        "The Wudlands — Sign in with your wallet.\n"
        "This is a free, off-chain signature to prove wallet ownership.\n"
        "No blockchain transaction will be sent and no funds will be spent.\n\n"
        f"Domain: {DOMAIN}\n"
        f"Wallet: {payload.address}\n"
        f"Nonce: {nonce}\n"
        f"Timestamp: {issued_at.isoformat()}\n"
        f"Session Duration: {SESSION_DURATION}\n"
        f"Expires: {expires_at.isoformat()}"
    )

    return ChallengeResponse(message=message, nonce=nonce)


@router.post("/verify")
async def verify_auth_signature(
    payload: SignedAuthMessageRequest,
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
):
    """
    Verify signed authentication message and create session.

    Process:
    1. Validate message format and expiry
    2. Check nonce uniqueness (replay protection)
    3. Verify cryptographic signature
    4. Create session token
    5. Set secure HTTP cookie
    6. Return session data

    Args:
        payload: SignedAuthMessageRequest with message, signature, and metadata
        response: FastAPI Response object to set cookie

    Returns:
        Session data without token (token is in secure cookie)

    Raises:
        HTTPException 401: Verification failed (bad signature, expired message, etc.)
        HTTPException 500: Server error
    """
    try:
        # Step 1: Validate message and signature
        is_valid, error = await validate_auth_message(
            payload.address,
            payload.message,
            payload.signature,
        )

        if not is_valid:
            raise HTTPException(status_code=401, detail=error)

        # Login keys (backend.key_accounts): record a new key account, or that a
        # key account now signs with a wallet. A full daily quota refuses here,
        # before any session exists.
        outcome = await key_accounts.note_login(
            payload.address,
            key=payload.keyAccount,
            network=key_accounts.network_of(
                request.headers.get("x-forwarded-for"),
                request.client.host if request.client else None,
                skip_hops=int(os.getenv("KEY_QUOTA_SKIP_HOPS", "0")),
            ),
        )
        if outcome == "refused":
            raise HTTPException(status_code=429, detail=key_accounts.QUOTA_REFUSED)

        # Step 2: Create session
        session = await create_session(
            address=payload.address,
            session_duration_hours=72,
        )

        # Count the player as online right away, past this instance's throttle.
        await _mark_active_quietly(session.address, force=True)

        # Log the wallet's DOT and WUD holdings, but only after the response
        # is sent - two Subscan round-trips shouldn't slow down the login. A
        # key made in the browser holds nothing yet, so key logins skip it.
        if not payload.keyAccount:
            background_tasks.add_task(log_login_balances, session.address)

        # Step 3: Set secure HTTP cookie
        max_age = int((session.expires_at - datetime.now(timezone.utc)).total_seconds())
        response.set_cookie(
            key="session_token",
            value=session.token,
            max_age=max_age,
            httponly=True,  # Prevent JavaScript access (XSS protection)
            secure=True,  # Only send over HTTPS
            samesite="Lax",  # CSRF protection
            path="/",
        )

        # Step 4: Return response (token not included, it's in the secure cookie)
        return {
            "address": session.address,
            "expiresAt": session.expires_at.isoformat(),
            "sessionDurationHours": session.session_duration_hours,
        }

    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except AuthenticationError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        print(f"Authentication error: {e}")
        raise HTTPException(
            status_code=500,
            detail="Authentication service error. Please try again.",
        )


@router.get("/me", response_model=UserInfoResponse)
async def get_current_user(address: str = Depends(get_current_address)):
    """
    Get current authenticated user information.

    Requires valid Authorization header with Bearer token.

    Returns:
        UserInfoResponse with wallet address and session expiry

    Example:
        Authorization: Bearer eyJhbGc...
    """
    # Get session to get expiry time
    # Note: In production, you'd store full session info
    # For this example, we just return the address
    from datetime import datetime, timedelta, timezone

    # Placeholder - in production, retrieve from session storage
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=72)).isoformat()

    return UserInfoResponse(
        address=address,
        expiresAt=expires_at,
        keyAccount=await key_accounts.key_account_info(address),
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(request: Request, response: Response):
    """
    Clear session and logout user.

    Deletes the secure session cookie.

    Returns:
        LogoutResponse with confirmation message
    """
    try:
        # Get token from cookie
        token = request.cookies.get("session_token")

        if token:
            session = await verify_session_token(token)
            if session:
                await remove_active_player(session.address)
            await clear_session(token)

        # Clear the session cookie
        response.delete_cookie(
            key="session_token",
            path="/",
            httponly=True,
            secure=True,
            samesite="Lax",
        )

        return LogoutResponse(message="Successfully logged out")

    except Exception as e:
        print(f"Logout error: {e}")
        raise HTTPException(status_code=500, detail="Logout failed")


@player_router.get("/me/characters/summaries")
async def get_my_character_summaries(address: str = Depends(get_current_address)):
    """Lightweight: just the character docs for the soul slot grid (no vault/home/blueprint)."""
    summaries = await get_character_summaries(address)
    return {"address": address, "characters": summaries}


@player_router.get("/me/characters/previews")
async def get_my_character_previews(address: str = Depends(get_current_address)):
    """Fastest possible grid load — reads only player_characters (one small doc)."""
    previews = await get_character_previews(address)
    return {"address": address, "characters": previews}


@player_router.get("/me/characters/{character_id}/full")
async def get_my_character_full(character_id: str, address: str = Depends(get_current_address)):
    """Full single-character load (gear, stats, blueprints, pc-injected fields).

    Home/camp/vault are NOT included — the frontend lazy-loads those.
    """
    char = await get_single_character(address, character_id)
    if char is None:
        raise HTTPException(status_code=404, detail="Character not found")
    # Lost in the dark (backend.foraging): no looking in until back.
    if ((char.get("foraging") or {}).get("activeForage") or {}).get("lost"):
        raise HTTPException(status_code=423, detail=f"{char.get('firstName') or 'This character'} is lost")
    return char


@player_router.get("/me/sky")
async def get_my_sky(address: str = Depends(get_current_address)):
    """The sky of souls: every hero's life star, the deleted ones too, and the story stars."""
    return await sky.get_sky(address)


@player_router.get("/me/gifts")
async def get_my_gifts(address: str = Depends(get_current_address)):
    """The gifts of the sky no hero has claimed yet (backend/gifts.py), with whether this
    account may claim them (a key account needs a wallet first) and how long a key account
    keeps one."""
    return await gifts.waiting(address)


class GiftClaimRequest(BaseModel):
    """A gift (its constellation, as `GET /me/gifts` names it) for one hero."""
    giftId: str = Field(min_length=1, max_length=200)
    characterId: str = Field(min_length=1, max_length=100)


@player_router.post("/me/gifts/claim")
async def claim_my_gift(payload: GiftClaimRequest, address: str = Depends(get_current_address)):
    """One gift to one of the player's living heroes; exactly one claim wins."""
    try:
        return await gifts.claim(address, payload.giftId, payload.characterId)
    except gifts.GiftRefused as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


class SkyTestRequest(BaseModel):
    """A made-up outcome for the star map."""
    characterId: str
    # Which test story: the same id always means the same star. It is shown as the title.
    storyId: str = Field(min_length=1, max_length=100)
    # The region of a new one; a story that has its star keeps it.
    genre: str
    # "ran": ran away - silver on the star map like "alive", worded "ran" (sky.RESULTS).
    result: Literal["success", "alive", "ran", "died"]


@player_router.post("/me/sky/test")
async def add_my_sky_test(payload: SkyTestRequest, address: str = Depends(get_current_address)):
    """Admins only: one of the caller's heroes "lives" a test story, so the star map can
    be tried before adventures open. Changes nothing but the caller's own map."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Only admins can add test outcomes")
    if not story_genres.is_genre(payload.genre):
        raise HTTPException(status_code=400, detail="Unknown genre")
    title = payload.storyId.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Enter an id")
    if not await get_database().characters.find_one({"address": address, "id": payload.characterId}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Character not found")
    # Hashed: what is typed may hold dots or dollar signs, which a database key can't.
    story_id = sky.TEST_PREFIX + hashlib.sha256(title.lower().encode()).hexdigest()[:16]
    if not await sky.record(address, story_id, title, [payload.genre.strip().lower()], {payload.characterId: payload.result}):
        raise HTTPException(status_code=409, detail="No star for this story: its genre has no region")
    # Each test outcome also uses one of the hero's 52 adventure weeks and joins their last
    # runs, so the stats page's weeks bar and run dots can be tried. Nothing else writes
    # `weeksUsed` or `recentRuns` yet: adventures will once they count weeks and record their
    # endings (ARCHITECTURE.md). A test, so no transaction.
    hero = await _record_test_run(address, payload.characterId, story_id, payload.result)
    return {**await sky.get_sky(address), **hero}


class SkyFillRequest(BaseModel):
    """Fill a region's large set with test stories, so it opens."""
    characterId: str
    # The region: the one of this genre.
    genre: str
    # Every test story's result; none: a random one each (success fills figures gold: a gift).
    result: Optional[Literal["success", "alive", "ran", "died"]] = None


@player_router.post("/me/sky/test/fill")
async def fill_my_sky_test(payload: SkyFillRequest, address: str = Depends(get_current_address)):
    """Admins only: test stories with random results take every free star of the large set
    of the genre's region, so the region opens and the opening can be tried. Changes nothing
    but the caller's own map (no weeks, no runs)."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Only admins can add test outcomes")
    genre = payload.genre.strip().lower()
    if not story_genres.is_genre(genre):
        raise HTTPException(status_code=400, detail="Unknown genre")
    if not await get_database().characters.find_one({"address": address, "id": payload.characterId}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Character not found")
    added = await sky.fill_tests(address, payload.characterId, genre, payload.result)
    return {**await sky.get_sky(address), "added": added}


TEST_WEEKS_PER_YEAR = 52
RECENT_RUNS = 13


async def _record_test_run(address: str, character_id: str, story_id: str, result: str) -> dict:
    characters = get_database().characters
    doc = await characters.find_one({"address": address, "id": character_id}, {"weeksUsed": 1, "recentRuns": 1}) or {}
    weeks = min(TEST_WEEKS_PER_YEAR, int(doc.get("weeksUsed") or 0) + 1)
    at = datetime.now(timezone.utc).isoformat()
    run = {"result": result, "at": at, "test": True}
    runs = (list(doc.get("recentRuns") or []) + [run])[-RECENT_RUNS:]
    # How the hero ended the test story, as an adventure keeps it (adventures._release_character).
    ending = {"ending": "success" if result == "success" else "failure", "ran": result == "ran", "died": result == "died", "at": at}
    await characters.update_one(
        {"address": address, "id": character_id},
        {"$set": {"weeksUsed": weeks, "recentRuns": runs, f"storyEndings.{story_id}": ending}},
    )
    return {"weeksUsed": weeks, "recentRuns": runs}


@player_router.delete("/me/sky/test")
async def clear_my_sky_tests(address: str = Depends(get_current_address)):
    """Admins only: take the test stories off the caller's star map again."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Only admins can clear test outcomes")
    await sky.forget_test_runs(address)
    return {**await sky.get_sky(address), "weeksUsed": 0}


# The Stories tab's try runs (backend/data/try-runs.json "open"): while open, every player
# can "live" a made-up story with a hero - Start Adventure, then Success, Failure, Ran away or
# Died - so stars, openings, gifts, the trial timer and claiming can be tried before real
# adventures. Test stories (sky.TEST_PREFIX, ids as the admins' test buttons make them), so
# scripts/reset_try_runs.py takes all of it back for every player.
TRY_RUNS_OPEN: bool = json.loads((Path(__file__).parent / "data" / "try-runs.json").read_text())["open"]


class TryRunRequest(BaseModel):
    """How a hero's made-up adventure ended."""
    characterId: str = Field(min_length=1, max_length=100)
    # The story's name: the same name is the same story (and star) again.
    title: str = Field(min_length=1, max_length=100)
    # Its region, for a new one; a story with its star keeps it.
    genre: str
    # success; alive = came back without success (a failure); ran = ran away; died = a red star
    # (the hero doesn't really die).
    result: Literal["success", "alive", "ran", "died"]
    # As `$meta_access` free: one star per player ever. Off: a paid story.
    free: bool = False


@player_router.post("/me/sky/try")
async def try_my_story(payload: TryRunRequest, address: str = Depends(get_current_address)):
    """A try run's end (TRY_RUNS_OPEN, else admins only): the story's star through the real
    `sky.record` (openings, gifts, the free-story rule), and like a test outcome a week used,
    a run dot and the story's ending on the hero. `star` false: a free story whose one star
    for this player is gone - the run still counts."""
    if not TRY_RUNS_OPEN and not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Try runs are closed")
    genre = payload.genre.strip().lower()
    if not story_genres.is_genre(genre):
        raise HTTPException(status_code=400, detail="Unknown genre")
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Name the story")
    if not await get_database().characters.find_one({"address": address, "id": payload.characterId}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Character not found")
    story_id = sky.TEST_PREFIX + hashlib.sha256(title.lower().encode()).hexdigest()[:16]
    star = await sky.record(
        address, story_id, title, [genre], {payload.characterId: payload.result},
        access="free" if payload.free else "paid",
    )
    hero = await _record_test_run(address, payload.characterId, story_id, payload.result)
    return {**await sky.get_sky(address), **hero, "star": star}


@player_router.get("/me/characters/{character_id}/home")
async def get_my_character_home(character_id: str, address: str = Depends(get_current_address)):
    """Lazy-load: this character's home items and itemBalances. First returns
    the player's own overdue market offers, so their goods are back home."""
    await market.sweep_expired(address)
    return await get_character_home(address, character_id)


@player_router.get("/me/characters/{character_id}/camp")
async def get_my_character_camp(character_id: str, address: str = Depends(get_current_address)):
    """Lazy-load: this character's camp items and itemBalances."""
    return await get_character_camp(address, character_id)


@player_router.get("/me/vault")
async def get_my_vault(address: str = Depends(get_current_address)):
    """Lazy-load: just the player vault (items + itemBalances)."""
    vault = await get_player_vault(address)
    return vault


@player_router.get("/me/player-status")
async def get_my_player_status(address: str = Depends(get_current_address)):
    """Lightweight: player_characters summary (status, tags, timers, crafting tiers per character)."""
    doc = await get_player_characters(address)
    if doc is None:
        return {"address": address, "characters": []}
    return doc


@player_router.get("/me/characters", response_model=PlayerDataResponse)
async def get_my_characters(address: str = Depends(get_current_address)):
    """Full character roster with vault, blueprints, homes, gear stats."""
    player = await get_player(address)
    if player is None:
        raise HTTPException(status_code=404, detail="No player record found for this address")

    return player.to_dict()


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


@player_router.get("/me/trappings-options", response_model=TrappingsOptionsResponse)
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


@player_router.get("/blueprint-categories", response_model=List[BlueprintCategoryResponse])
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


@player_router.get("/profession-blueprints")
async def get_profession_blueprints():
    """
    Lore/reference data: every blueprint each profession can start with (its
    own and offered lists in data/profession-blueprints.json), with each
    blueprint family's name, kind and tier names. Powers the "Blueprints"
    section of the /characters page. No auth needed.
    """
    return profession_blueprint_summary()


@player_router.get("/resource-catalog", response_model=List[ResourceItemResponse])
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


@player_router.get("/tool-catalog", response_model=List[ToolItemResponse])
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


@player_router.get("/item-catalog", response_model=List[ItemCatalogEntryResponse])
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


class TransferAmountRequest(BaseModel):
    """How much of a resource/tool to move between a character and the player's shared vault."""

    amount: int = Field(..., gt=0, description="Quantity to transfer - must be positive")


class ItemBalanceLocationAmountRequest(BaseModel):
    """How much of a character's own flat itemBalances row to act on, and
    which of its two possible buckets (see ItemDetailPopup's own
    `location` prop) to actually target - there's no instance to read the
    real location off of the way an item instance's own row carries it."""

    amount: int = Field(..., gt=0, description="Quantity to move - must be positive")
    location: Literal["home", "camp", "backpack", "saddlepack", "cart"] = Field(
        "home", description="Which of the character's own itemBalances buckets to act on"
    )


@player_router.post("/me/characters/{character_id}/tools/{tool_id}/check-in", response_model=PlayerDataResponse)
async def check_in_tool_route(
    character_id: str, tool_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `tool_id` from one of the player's characters back into the shared vault."""
    try:
        player = await check_in_item_balance(address, character_id, tool_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough on that character")

    return player.to_dict()


class StartForageRequest(BaseModel):
    missionId: str = Field(..., description="Foraging mission id (see GET .../foraging - each site's mission.id)")


def _foraging_http_error(exc: "foraging.ForagingError") -> HTTPException:
    return HTTPException(status_code=exc.status, detail=str(exc))


@player_router.get("/me/characters/{character_id}/foraging")
async def get_foraging_route(character_id: str, address: str = Depends(get_current_address)):
    """The character's foraging sites (one per resource family its
    professions cover, each with a suggested mission and its remaining
    pool), plus any trip in progress and the last trip's finds."""
    try:
        return await foraging.get_foraging_state(address, character_id)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


@player_router.post("/me/characters/{character_id}/foraging/start")
async def start_foraging_route(
    character_id: str, payload: StartForageRequest, address: str = Depends(get_current_address)
):
    """Send the character on a timed foraging trip. Collect with .../foraging/finish once it's back."""
    try:
        return await foraging.start_forage(address, character_id, payload.missionId)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


@player_router.post("/me/characters/{character_id}/foraging/finish")
async def finish_foraging_route(character_id: str, address: str = Depends(get_current_address)):
    """Collect a returned trip - the finds go to the shared vault. Returns {result, state}."""
    try:
        return await foraging.finish_forage(address, character_id)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


class ForgetSiteRequest(BaseModel):
    familyId: str = Field(..., description="The site's resource family (see GET .../foraging - each site's familyId)")


@player_router.post("/me/characters/{character_id}/foraging/forget")
async def forget_foraging_site_route(
    character_id: str, payload: ForgetSiteRequest, address: str = Depends(get_current_address)
):
    """Give up a foraging site for good - what it still holds is gone for the slot. Returns the state."""
    try:
        return await foraging.forget_site(address, character_id, payload.familyId)
    except foraging.ForagingError as exc:
        raise _foraging_http_error(exc)


class EatRequest(BaseModel):
    """One unit of preserved food to eat, and where it's taken from."""

    itemId: str = Field(..., description="Concrete food id, e.g. jerky_2")
    location: str = Field(..., description="'home' | 'camp' | 'backpack' | 'saddlepack' | 'cart'")


@player_router.post("/me/characters/{character_id}/eat", response_model=PlayerDataResponse)
async def eat_route(character_id: str, payload: EatRequest, address: str = Depends(get_current_address)):
    """Eat one unit of preserved food (backend.food.eat_preserved): it heals
    lost points in its group. The meal is on the character as meals.last."""
    try:
        await food.eat_preserved(address, character_id, payload.itemId, payload.location)
    except food.FoodError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    player = await get_player(address)
    return player.to_dict()


class CraftItemRequest(BaseModel):
    """Which tier of a recipe's output to craft, and how many units in one batch."""

    tier: int = Field(..., gt=0, description="Tier of the item to craft")
    count: int = Field(1, ge=1, description="How many units to craft in one batch - ingredients scale, the timer doesn't")


@player_router.post("/me/characters/{character_id}/craft/{family_id}/start", response_model=PlayerDataResponse)
async def start_craft_route(
    character_id: str, family_id: str, payload: CraftItemRequest, address: str = Depends(get_current_address)
):
    """
    Begins crafting `family_id` at the given tier for one of the player's
    characters: checks ingredients/tool/blueprint against the player's
    shared vault, transfers whatever's needed onto the character, and
    starts a timer, its length scaled by the recipe's own raw-material
    cost (see `backend.players._craft_duration_seconds`), returned as the
    character's `activeCraft.readyAt`. The output isn't produced yet - call
    `.../craft/finish` once that timer elapses.
    """
    try:
        player = await start_craft(address, character_id, family_id, payload.tier, payload.count)
    except CraftRefused as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="Character not found")

    return player.to_dict()


@player_router.post("/me/characters/{character_id}/craft/finish", response_model=PlayerDataResponse)
async def finish_craft_route(character_id: str, address: str = Depends(get_current_address)):
    """
    Completes one of the player's character's in-progress craft, once its
    `activeCraft.readyAt` timer has elapsed. The crafted output lands in
    the player's shared vault, not on the character directly - check it
    out afterward.
    """
    try:
        player = await finish_craft(address, character_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No craft in progress on that character, or its timer isn't up yet")

    return player.to_dict()


class EquipItemRequest(BaseModel):
    """Which body slot(s) to equip an item instance into."""

    slots: List[str] = Field(..., description="One slot for an ordinary item, or both for a twoHanded item")
    amount: Optional[int] = Field(None, description="For stackable balance items: how many to equip (default 1)")
    location: Optional[str] = Field(None, description="Source bucket for balance equips: home, backpack, saddlepack, cart")


@player_router.post("/me/characters/{character_id}/items/{instance_id}/equip")
async def equip_item_route(
    character_id: str, instance_id: str, payload: EquipItemRequest, address: str = Depends(get_current_address)
):
    """Equip one of a character's own item instances into `slots` - also doubles as the reslot action for an already-equipped instance (e.g. swap hands, move a dagger to its Girdle slot)."""
    try:
        result = await equip_item(address, character_id, instance_id, payload.slots, amount=payload.amount, from_location=payload.location)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if result is None:
        raise HTTPException(status_code=404, detail="No matching instance on that character, or slot(s) occupied")

    return {"ok": True}


@player_router.post(
    "/me/characters/{character_id}/items/{instance_id}/equip-from-pool", response_model=PlayerDataResponse
)
async def equip_item_from_pool_route(
    character_id: str, instance_id: str, payload: EquipItemRequest, address: str = Depends(get_current_address)
):
    """Equip one item instance straight from the player's shared vault into `slots`, without routing through the backpack."""
    try:
        player = await equip_item_from_pool(address, character_id, instance_id, payload.slots, amount=payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault, or slot(s) occupied")

    return player.to_dict()


class UnequipItemRequest(BaseModel):
    """Optional explicit move destination - omit for the automatic in-adventure-driven vault/home choice."""

    destination: Optional[str] = Field(
        None,
        description='"backpack" or "saddlepack" to skip the automatic vault/home choice and stay on this character',
    )
    amount: Optional[int] = Field(None, description="For stackable balance items: how many to unequip (default all)")


@player_router.post("/me/characters/{character_id}/items/{instance_id}/unequip")
async def unequip_item_route(
    character_id: str,
    instance_id: str,
    payload: Optional[UnequipItemRequest] = None,
    address: str = Depends(get_current_address),
):
    """
    Unequip one of a character's item instances. With no body (or an
    empty one), the destination is automatic - home while the character
    is in_adventure, the shared vault otherwise (see unequip_item). Pass
    {"destination": "backpack"} or {"destination": "saddlepack"} to send
    it straight to one of this character's own carry locations instead.
    """
    try:
        result = await unequip_item(address, character_id, instance_id, payload.destination if payload else None, amount=payload.amount if payload else None)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="No matching equipped instance on that character")

    return {"ok": True}


class CheckOutItemInstanceRequest(BaseModel):
    """Optional explicit carry location - defaults to "backpack"."""

    destination: str = Field(
        "backpack", description='"backpack" (capacity-gated) or "saddlepack" (uncapped, requires one equipped)'
    )


@player_router.post("/me/characters/{character_id}/items/{instance_id}/vault-to-backpack")
async def check_out_item_instance_to_backpack_route(
    character_id: str,
    instance_id: str,
    address: str = Depends(get_current_address),
):
    """Move one item instance from the player's shared pool onto a character's backpack (capacity-gated)."""
    try:
        result = await check_out_item_instance(address, character_id, instance_id, "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")
    return {"ok": True}


@player_router.post("/me/characters/{character_id}/items/{instance_id}/vault-to-saddlepack")
async def check_out_item_instance_to_saddlepack_route(
    character_id: str,
    instance_id: str,
    address: str = Depends(get_current_address),
):
    """Move one item instance from the player's shared pool onto a character's saddlepack (capacity-gated)."""
    try:
        result = await check_out_item_instance(address, character_id, instance_id, "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")
    return {"ok": True}


@player_router.post("/me/characters/{character_id}/items/{instance_id}/vault-to-cart")
async def check_out_item_instance_to_cart_route(
    character_id: str,
    instance_id: str,
    address: str = Depends(get_current_address),
):
    """Move one item instance from the player's shared pool onto a character's cart (capacity-gated)."""
    try:
        result = await check_out_item_instance(address, character_id, instance_id, "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")
    return {"ok": True}


@player_router.post("/me/characters/{character_id}/items/{instance_id}/vault-to-home")
async def check_out_item_instance_to_home_route(
    character_id: str,
    instance_id: str,
    address: str = Depends(get_current_address),
):
    """Move one item instance from the player's shared pool into a character's home (no capacity limit)."""
    try:
        result = await check_out_item_instance(address, character_id, instance_id, "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not result:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")
    return {"ok": True}


@player_router.post("/me/characters/{character_id}/items/{instance_id}/to-vault", response_model=PlayerDataResponse)
async def check_in_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Move one item instance from a character's backpack/saddlepack/home back into the player's shared pool."""
    player = await check_in_item_instance(address, character_id, instance_id)
    if player is None:
        raise HTTPException(status_code=404, detail="No matching instance on that character")

    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/home-to-backpack", response_model=PlayerDataResponse)
async def move_home_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "home", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching home instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/home-to-saddlepack", response_model=PlayerDataResponse)
async def move_home_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "home", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching home instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-home", response_model=PlayerDataResponse)
async def move_backpack_item_to_home_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "backpack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpacked instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-saddlepack", response_model=PlayerDataResponse)
async def move_backpack_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "backpack", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpacked instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-backpack", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "saddlepack", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepacked instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-home", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_home_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "saddlepack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepacked instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-home", response_model=PlayerDataResponse)
async def move_cart_item_to_home_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "cart", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-backpack", response_model=PlayerDataResponse)
async def move_cart_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "cart", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-saddlepack", response_model=PlayerDataResponse)
async def move_cart_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "cart", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/home-to-cart", response_model=PlayerDataResponse)
async def move_home_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    """Move one item instance from home into a character's cart."""
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "home", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail="No matching home instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-cart", response_model=PlayerDataResponse)
async def move_backpack_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "backpack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpack instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-cart", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item(address, character_id, instance_id, "saddlepack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepack instance on that character")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/vault-to-backpack", response_model=PlayerDataResponse
)
async def check_out_item_balance_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from the player's shared vault straight into this character's own backpack, in one all-or-nothing hop."""
    try:
        player = await check_out_item_balance_to_backpack(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/vault-to-saddlepack", response_model=PlayerDataResponse
)
async def check_out_item_balance_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from the player's shared vault straight into this character's own saddlepack, in one all-or-nothing hop."""
    try:
        player = await check_out_item_balance_to_saddlepack(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/vault-to-cart", response_model=PlayerDataResponse
)
async def check_out_item_balance_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from the player's shared vault straight into this character's cart."""
    try:
        player = await check_out_item_balance_to_cart(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/vault-to-home", response_model=PlayerDataResponse
)
async def check_out_item_balance_to_home_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from the player's shared vault into this character's home (no capacity limit)."""
    try:
        player = await check_out_item_balance(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/to-vault", response_model=PlayerDataResponse
)
async def check_in_item_balance_route(
    character_id: str,
    item_id: str,
    payload: ItemBalanceLocationAmountRequest,
    address: str = Depends(get_current_address),
):
    """Move `amount` of `item_id` from one of the player's characters (home or backpack) back into the shared vault."""
    try:
        player = await check_in_item_balance(
            address, character_id, item_id, payload.amount, location=payload.location
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough on that character")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/home-to-backpack", response_model=PlayerDataResponse
)
async def load_item_balance_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "home", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in home")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-home", response_model=PlayerDataResponse
)
async def unload_item_balance_from_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "backpack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the backpack")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/home-to-saddlepack", response_model=PlayerDataResponse
)
async def load_item_balance_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "home", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in home")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-home", response_model=PlayerDataResponse
)
async def unload_item_balance_from_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "saddlepack", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the saddlepack")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-saddlepack", response_model=PlayerDataResponse
)
async def move_item_balance_backpack_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "backpack", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the backpack")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-backpack", response_model=PlayerDataResponse
)
async def move_item_balance_saddlepack_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "saddlepack", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the saddlepack")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/home-to-cart", response_model=PlayerDataResponse
)
async def load_item_balance_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "home", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in home")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-cart", response_model=PlayerDataResponse
)
async def move_item_balance_backpack_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "backpack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the backpack")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-cart", response_model=PlayerDataResponse
)
async def move_item_balance_saddlepack_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "saddlepack", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the saddlepack")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-home", response_model=PlayerDataResponse
)
async def unload_item_balance_from_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "cart", "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-backpack", response_model=PlayerDataResponse
)
async def move_item_balance_cart_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "cart", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-saddlepack", response_model=PlayerDataResponse
)
async def move_item_balance_cart_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_balance(address, character_id, item_id, payload.amount, "cart", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-vault", response_model=PlayerDataResponse
)
async def check_in_item_balance_from_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Move `amount` of `item_id` from a character's cart into the shared vault."""
    try:
        player = await check_in_item_balance_from_cart(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the cart")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/destroy", response_model=PlayerDataResponse)
async def destroy_item_instance_route(character_id: str, instance_id: str, address: str = Depends(get_current_address)):
    """Permanently delete one item instance from the player's shared vault."""
    player = await destroy_item_instance(address, character_id, instance_id)
    if player is None:
        raise HTTPException(status_code=404, detail="No matching instance in the shared vault")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/destroy", response_model=PlayerDataResponse
)
async def destroy_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Permanently delete `amount` of `item_id` from the player's shared vault."""
    try:
        player = await destroy_item_balance(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough in the shared vault")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/items/{instance_id}/destroy-from-character", response_model=PlayerDataResponse
)
async def destroy_character_item_instance_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    """Permanently delete one item instance from the character's own backpack/body."""
    player = await destroy_character_item_instance(address, character_id, instance_id)
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpack/body instance on that character")

    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/destroy-from-character", response_model=PlayerDataResponse
)
async def destroy_character_item_balance_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    """Permanently delete `amount` of `item_id` from the character's own itemBalances."""
    try:
        player = await destroy_character_item_balance(address, character_id, item_id, payload.amount)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if player is None:
        raise HTTPException(status_code=404, detail="No matching character, or not enough on that character")

    return player.to_dict()


class StorageShownSelection(BaseModel):
    """What the storage grid showed when Burn all / Pack all was pressed:
    only these instances and stacked amounts are acted on. No body at all =
    everything in storage."""

    instanceIds: List[str] = Field(default_factory=list)
    balances: Dict[str, int] = Field(default_factory=dict)


def _shown(payload: Optional[StorageShownSelection]) -> dict:
    if payload is None:
        return {}
    return {"instance_ids": payload.instanceIds, "balances": payload.balances}


# ── Trade market (backend.market) ───────────────────────────────────────────

class MarketAskRequest(BaseModel):
    itemId: str
    qty: int = Field(..., gt=0)
    minCondition: Optional[int] = Field(None, description="Condition-tracked asks only: 4 new .. 1 broken")


class MarketOfferRequest(BaseModel):
    instanceIds: List[str] = Field(default_factory=list)
    balances: Dict[str, int] = Field(default_factory=dict)
    ask: MarketAskRequest


_OFFER_GONE = "This offer is no longer available"


@player_router.get("/market/offers")
async def list_market_offers(
    familyId: Optional[str] = None,
    tiers: Optional[str] = None,
    after: Optional[str] = None,
    limit: int = market.PAGE_SIZE,
    address: str = Depends(get_current_address),
):
    """Other players' open offers, newest first, `limit` (at most the page
    size) at a time; `pages` holds the cursors of the following pages.
    `tiers` ("1,3") keeps offers giving goods of those tiers."""
    await market.sweep_expired()
    tier_list = [int(t) for t in (tiers or "").split(",") if t.strip().isdigit() and 1 <= int(t) <= 6]
    return await market.list_offers(
        address,
        family_id=familyId,
        after=after,
        limit=max(1, min(limit, market.PAGE_SIZE)),
        tiers=tier_list or None,
    )


@player_router.get("/market/my-offers")
async def list_my_market_offers(address: str = Depends(get_current_address)):
    await market.sweep_expired(address)
    return {"offers": await market.my_offers(address), "maxOpen": market.MAX_OPEN_OFFERS}


@player_router.post("/me/characters/{character_id}/market/offers", response_model=PlayerDataResponse)
async def create_market_offer(
    character_id: str,
    payload: MarketOfferRequest,
    address: str = Depends(get_current_address),
):
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_MARKET)
    await market.sweep_expired(address)
    try:
        offer = await market.create_offer(
            address, character_id, payload.instanceIds, payload.balances, payload.ask.model_dump()
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if offer is None:
        raise HTTPException(status_code=404, detail="No matching character")
    return (await get_player(address)).to_dict()


@player_router.post("/me/characters/{character_id}/market/offers/{offer_id}/accept", response_model=PlayerDataResponse)
async def accept_market_offer(character_id: str, offer_id: str, address: str = Depends(get_current_address)):
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_MARKET)
    try:
        done = await market.accept_offer(address, character_id, offer_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not done:
        raise HTTPException(status_code=409, detail=_OFFER_GONE)
    return (await get_player(address)).to_dict()


@player_router.post("/market/offers/{offer_id}/cancel", response_model=PlayerDataResponse)
async def cancel_market_offer(offer_id: str, address: str = Depends(get_current_address)):
    if not await market.cancel_offer(address, offer_id):
        raise HTTPException(status_code=409, detail=_OFFER_GONE)
    return (await get_player(address)).to_dict()


@player_router.post("/market/offers/{offer_id}/delete")
async def delete_closed_market_offer(offer_id: str, address: str = Depends(get_current_address)):
    """Removes one of the caller's sold, cancelled or expired offers from "My offers"."""
    if not await market.delete_closed_offer(address, offer_id):
        raise HTTPException(status_code=409, detail=_OFFER_GONE)
    return {"ok": True}


@player_router.post("/me/characters/{character_id}/home/burn-all", response_model=PlayerDataResponse)
async def destroy_all_home_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    player = await destroy_all_storage(address, character_id, "home", **_shown(payload))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing to burn")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/home/move-all-to-backpack", response_model=PlayerDataResponse)
async def move_all_home_to_backpack_route(character_id: str, address: str = Depends(get_current_address)):
    """Move as much of this character's home contents into their backpack as will fit."""
    try:
        player = await move_all_storage_to_backpack(address, character_id, "home")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Home is already empty")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/home/move-all-to-bags")
async def move_all_home_to_bags_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    """Move home contents into bags (cart first, then saddlepack, then backpack)."""
    try:
        result = await move_all_storage_to_bags(address, character_id, "home", **_shown(payload))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Home is already empty")
    return {"ok": True}


class BulkMoveBalanceEntry(BaseModel):
    id: str
    amount: int = Field(..., gt=0)


class BulkMoveHomeRequest(BaseModel):
    destination: str = Field(..., description="backpack | saddlepack | vault")
    instanceIds: List[str] = Field(default_factory=list)
    balances: List[BulkMoveBalanceEntry] = Field(default_factory=list)


class SalvageYieldResponse(BaseModel):
    """The four components _yield_breakdown.total adds up to - so the
    salvage popup can print each contributing line, not just the total."""

    base: int
    skill: int
    tool: int
    charm: int
    total: int


class SalvageRecoveredLineResponse(BaseModel):
    """One line of a recovery breakdown, e.g. "1 iron bar" or the leftover
    "2 iron ore"."""

    familyId: str
    id: str
    name: str
    tier: int
    category: str
    qty: int


class SalvageMaterialResponse(BaseModel):
    """One raw material's full salvage line: its full recoverable-chain
    total for one unit of the item, the yield% that applies to it, and the
    denomination breakdown of what's actually handed back."""

    rawFamilyId: str
    rawName: str
    totalUnits: int
    yieldBreakdown: SalvageYieldResponse
    recoveredUnits: int
    recovered: List[SalvageRecoveredLineResponse]
    minimumBonus: int = Field(
        0, description="Units added by the damaged/broken minimum (data/item-conditions.json salvageMinimum), already in recoveredUnits",
    )


class SalvagePreviewResponse(BaseModel):
    materials: List[SalvageMaterialResponse]
    condition: str = "new"


def _to_salvage_preview_response(recoveries) -> SalvagePreviewResponse:
    return SalvagePreviewResponse(materials=[
        SalvageMaterialResponse(
            rawFamilyId=r.raw_family_id,
            rawName=r.raw_name,
            totalUnits=r.total_units,
            yieldBreakdown=SalvageYieldResponse(
                base=r.yield_breakdown.base,
                skill=r.yield_breakdown.skill,
                tool=r.yield_breakdown.tool,
                charm=r.yield_breakdown.charm,
                total=r.yield_breakdown.total,
            ),
            recoveredUnits=r.recovered_units,
            minimumBonus=r.minimum_bonus,
            recovered=[
                SalvageRecoveredLineResponse(
                    familyId=line.family_id, id=line.concrete_id, name=line.name,
                    tier=line.tier, category=line.category, qty=line.qty,
                )
                for line in r.recovered
            ],
        )
        for r in recoveries
    ])


class HomeSalvagePreviewRowResponse(BaseModel):
    """One salvageable home item instance/itemBalance - what salvaging ALL
    of it would hand back, "as if" (see preview_home_salvage), not yet
    actually salvaged. `materials` is the exact same per-raw-family
    breakdown (name, yield%, recovered/total units) a single item's own
    salvage-preview popup shows, one row per raw family this thing's own
    recipe chain touches."""

    id: str
    kind: Literal["instance", "balance"]
    name: str
    tier: int
    owned: int
    materials: List[SalvageMaterialResponse]
    preselected: bool = True
    condition: str = "new"


class HomeSalvagePreviewResponse(BaseModel):
    rows: List[HomeSalvagePreviewRowResponse]


class SalvageHomeRequest(BaseModel):
    selected: List[str] = Field(
        ..., description="Ids (instanceId or item_id) of the preview rows to actually salvage"
    )


# ---------------------------------------------------------------------------
# Camp storage routes (mirror home routes with storage_type="camp")
# ---------------------------------------------------------------------------

@player_router.post("/me/characters/{character_id}/camp/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_camp_route(
    character_id: str, payload: BulkMoveHomeRequest, address: str = Depends(get_current_address)
):
    if payload.destination not in ("backpack", "saddlepack", "cart"):
        raise HTTPException(status_code=400, detail="destination must be backpack, saddlepack, or cart")
    try:
        player = await bulk_move_storage(
            address, character_id, "camp", payload.destination,
            payload.instanceIds,
            [e.model_dump() for e in payload.balances],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing moved")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/camp/burn-all", response_model=PlayerDataResponse)
async def destroy_all_camp_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    player = await destroy_all_storage(address, character_id, "camp", **_shown(payload))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing to burn")
    return player.to_dict()


@player_router.get("/me/characters/{character_id}/camp/salvage-preview", response_model=HomeSalvagePreviewResponse)
async def preview_camp_salvage_route(
    character_id: str,
    selected: Optional[str] = None,
    address: str = Depends(get_current_address),
):
    selected_ids = selected.split(",") if selected else None
    rows = await preview_home_salvage(address, character_id, selected_ids=selected_ids, storage_type="camp")
    if rows is None:
        raise HTTPException(status_code=404, detail="No matching character")
    return HomeSalvagePreviewResponse(
        rows=[
            HomeSalvagePreviewRowResponse(
                id=row["id"],
                kind=row["kind"],
                name=row["name"],
                tier=row["tier"],
                owned=row["owned"],
                materials=_to_salvage_preview_response(row["recoveries"]).materials,
                preselected=row.get("preselected", True),
                condition=row.get("condition", "new"),
            )
            for row in rows
        ]
    )


@player_router.post("/me/characters/{character_id}/camp/salvage-all", response_model=PlayerDataResponse)
async def salvage_camp_route(
    character_id: str, payload: SalvageHomeRequest, address: str = Depends(get_current_address)
):
    player = await salvage_home(address, character_id, payload.selected, storage_type="camp")
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing selected salvaged")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/camp/move-all-to-backpack", response_model=PlayerDataResponse)
async def move_all_camp_to_backpack_route(character_id: str, address: str = Depends(get_current_address)):
    try:
        player = await move_all_storage_to_backpack(address, character_id, "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Camp storage is already empty")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/camp/move-all-to-bags")
async def move_all_camp_to_bags_route(
    character_id: str,
    payload: Optional[StorageShownSelection] = None,
    address: str = Depends(get_current_address),
):
    try:
        result = await move_all_storage_to_bags(address, character_id, "camp", **_shown(payload))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="Camp storage is already empty")
    return {"ok": True}


@player_router.post("/me/characters/{character_id}/items/{instance_id}/camp-to-backpack", response_model=PlayerDataResponse)
async def move_camp_item_to_backpack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "camp", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching camp instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/camp-to-saddlepack", response_model=PlayerDataResponse)
async def move_camp_item_to_saddlepack_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "camp", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching camp instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/camp-to-cart", response_model=PlayerDataResponse)
async def move_camp_item_to_cart_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_storage_item_to_container(address, character_id, instance_id, "camp", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching camp instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/backpack-to-camp", response_model=PlayerDataResponse)
async def move_backpack_item_to_camp_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "backpack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching backpacked instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/saddlepack-to-camp", response_model=PlayerDataResponse)
async def move_saddlepack_item_to_camp_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "saddlepack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching saddlepacked instance on that character")
    return player.to_dict()


@player_router.post("/me/characters/{character_id}/items/{instance_id}/cart-to-camp", response_model=PlayerDataResponse)
async def move_cart_item_to_camp_route(
    character_id: str, instance_id: str, address: str = Depends(get_current_address)
):
    try:
        player = await move_container_item_to_storage(address, character_id, instance_id, "cart", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No matching cart instance on that character")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/camp-to-backpack", response_model=PlayerDataResponse
)
async def move_camp_balance_to_backpack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "camp", "backpack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/backpack-to-camp", response_model=PlayerDataResponse
)
async def move_backpack_balance_to_camp_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "backpack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/camp-to-saddlepack", response_model=PlayerDataResponse
)
async def move_camp_balance_to_saddlepack_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "camp", "saddlepack")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/saddlepack-to-camp", response_model=PlayerDataResponse
)
async def move_saddlepack_balance_to_camp_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "saddlepack", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/camp-to-cart", response_model=PlayerDataResponse
)
async def move_camp_balance_to_cart_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await load_balance_from_storage(address, character_id, item_id, payload.amount, "camp", "cart")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@player_router.post(
    "/me/characters/{character_id}/item-balances/{item_id}/cart-to-camp", response_model=PlayerDataResponse
)
async def move_cart_balance_to_camp_route(
    character_id: str, item_id: str, payload: TransferAmountRequest, address: str = Depends(get_current_address)
):
    try:
        player = await unload_balance_to_storage(address, character_id, item_id, payload.amount, "cart", "camp")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Not found")
    return player.to_dict()


@player_router.get("/me/characters/{character_id}/home/salvage-preview", response_model=HomeSalvagePreviewResponse)
async def preview_home_salvage_route(
    character_id: str,
    selected: Optional[str] = None,
    address: str = Depends(get_current_address),
):
    """What holding the chopping block down would salvage. When `selected` is a comma-separated list of IDs, only those items (plus contents of selected containers) are returned."""
    selected_ids = selected.split(",") if selected else None
    rows = await preview_home_salvage(address, character_id, selected_ids=selected_ids)
    if rows is None:
        raise HTTPException(status_code=404, detail="No matching character")

    return HomeSalvagePreviewResponse(
        rows=[
            HomeSalvagePreviewRowResponse(
                id=row["id"],
                kind=row["kind"],
                name=row["name"],
                tier=row["tier"],
                owned=row["owned"],
                materials=_to_salvage_preview_response(row["recoveries"]).materials,
                preselected=row.get("preselected", True),
                condition=row.get("condition", "new"),
            )
            for row in rows
        ]
    )


@player_router.post("/me/characters/{character_id}/home/salvage-all", response_model=PlayerDataResponse)
async def salvage_home_route(
    character_id: str, payload: SalvageHomeRequest, address: str = Depends(get_current_address)
):
    """Salvage every selected home item/itemBalance at once, crediting recovered materials straight into home."""
    player = await salvage_home(address, character_id, payload.selected)
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing selected salvaged")

    return player.to_dict()


@player_router.post("/me/characters/{character_id}/home/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_home_route(
    character_id: str, payload: BulkMoveHomeRequest, address: str = Depends(get_current_address)
):
    if payload.destination not in ("backpack", "saddlepack", "cart", "vault"):
        raise HTTPException(status_code=400, detail="destination must be backpack, saddlepack, cart, or vault")
    try:
        player = await bulk_move_storage(
            address, character_id, "home", payload.destination,
            payload.instanceIds,
            [e.model_dump() for e in payload.balances],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing moved")
    return player.to_dict()


class BulkMoveVaultRequest(BaseModel):
    destination: str = Field(..., description="backpack | saddlepack")
    instanceIds: List[str] = Field(default_factory=list)
    balances: List[BulkMoveBalanceEntry] = Field(default_factory=list)


@player_router.post("/me/characters/{character_id}/vault/bulk-move", response_model=PlayerDataResponse)
async def bulk_move_vault_route(
    character_id: str, payload: BulkMoveVaultRequest, address: str = Depends(get_current_address)
):
    """Move multiple items from vault to backpack, saddlepack, cart, or home in one call."""
    if payload.destination not in ("backpack", "saddlepack", "cart", "home"):
        raise HTTPException(status_code=400, detail="destination must be backpack, saddlepack, cart, or home")
    player = await bulk_move_vault(
        address, character_id, payload.destination,
        payload.instanceIds,
        [e.model_dump() for e in payload.balances],
    )
    if player is None:
        raise HTTPException(status_code=404, detail="Nothing moved")
    return player.to_dict()


def _to_portrait_area(model: PortraitAreaResponse) -> PortraitArea:
    """PortraitAreaResponse (camelCase, request or response) -> the PortraitArea
    dataclass (snake_case) - not a blind **model_dump() spread since
    aspectRatio/aspect_ratio don't share a name."""
    return PortraitArea(x=model.x, y=model.y, width=model.width, height=model.height, aspect_ratio=model.aspectRatio)


@player_router.post("/me/characters", response_model=PlayerDataResponse)
async def create_character(
    payload: CreateCharacterRequest, address: str = Depends(get_current_address)
):
    """
    Save a character built by the Soul Creation wizard and grant its
    starting resource kit.

    Called from the wizard's last ("Trappings") page - this is the
    only place a character is ever persisted; the soul slot the player
    clicked to enter the wizard travels with it as slotNumber.
    """
    # Names reach stories, messages and other players: letters only, see
    # backend/character_names.py - each name, and both together as
    # "first surname". Stored in their normalised form.
    try:
        first_name, last_name = character_names.clean_full_name(payload.firstName, payload.lastName)
    except character_names.InvalidName as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # What the wizard can hand out, checked again - see backend/character_creation.py:
    # the age range and how many points Body and Soul hold at that age, the
    # gender, race and birthsign, and the professions (how many the age allows).
    try:
        character_creation.check_attributes(payload.age_month, payload.attr.model_dump())
        character_creation.check_choices(
            payload.age_month, payload.gender, payload.raceGroup, payload.race, payload.birthsign,
            [payload.profession1, payload.profession2, payload.profession3],
        )
    except character_creation.InvalidCharacter as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        trappings = resolve_trapping_options([payload.profession1, payload.profession2, payload.profession3])
        blueprint_trappings = resolve_blueprint_trapping_options(
            [payload.profession1, payload.profession2, payload.profession3]
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    eligible_item_ids = {item.id for item in trappings.items}
    spent_by_tier: Dict[int, int] = {}
    for resource_id, amount in payload.selectedResources.items():
        if amount <= 0:
            raise HTTPException(status_code=400, detail=f"Invalid amount for {resource_id}")
        if resource_id not in eligible_item_ids:
            raise HTTPException(
                status_code=400, detail=f"{resource_id} is not available for the chosen professions"
            )
        tier = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID[resource_id].tier
        spent_by_tier[tier] = spent_by_tier.get(tier, 0) + amount
    for tier, spent in spent_by_tier.items():
        if spent > trappings.tier_pools[tier]:
            raise HTTPException(status_code=400, detail=f"Tier {tier} selection exceeds the allotted pool")

    # Greedily match each pick against the pool it's eligible for, consuming
    # that pool's count - a blueprint id is never eligible for more than one
    # pool (each pool is one tier), so match order doesn't matter.
    if len(set(payload.selectedBlueprints)) != len(payload.selectedBlueprints):
        raise HTTPException(status_code=400, detail="The same blueprint can only be picked once")
    allowed_picks = sum(pool.rule.count for pool in blueprint_trappings.pools)
    if len(payload.selectedBlueprints) > allowed_picks:
        raise HTTPException(
            status_code=400, detail=f"Only {allowed_picks} starting blueprint(s) can be picked"
        )
    remaining_by_pool = {i: pool.rule.count for i, pool in enumerate(blueprint_trappings.pools)}
    eligible_ids_by_pool = {i: {item.id for item in pool.items} for i, pool in enumerate(blueprint_trappings.pools)}
    for blueprint_id in payload.selectedBlueprints:
        matched_pool = next(
            (i for i in remaining_by_pool if blueprint_id in eligible_ids_by_pool[i] and remaining_by_pool[i] > 0),
            None,
        )
        if matched_pool is None:
            raise HTTPException(
                status_code=400, detail=f"{blueprint_id} is not available for the chosen professions"
            )
        remaining_by_pool[matched_pool] -= 1

    # First filled slot becomes the starting prime, whether that's slot 1,
    # 2, or 3 - the Trappings step always fills profession1 first in
    # practice (see SoulCreation.tsx's own age-gating for slots 2/3), but
    # this doesn't assume that ordering server-side, just "whichever slot
    # actually has something". "none" only if literally none of the three
    # were chosen.
    prime_profession = next(
        (
            slot
            for slot, profession in (
                ("prof1", payload.profession1),
                ("prof2", payload.profession2),
                ("prof3", payload.profession3),
            )
            if profession != "none"
        ),
        "none",
    )

    character = Character(
        slot_number=payload.slotNumber,
        first_name=first_name,
        last_name=last_name,
        age_month=payload.age_month,
        gender=payload.gender,
        race_group=payload.raceGroup,
        race=payload.race,
        portrait_url=payload.portraitUrl,
        birthsign=payload.birthsign,
        portrait_zoom=payload.portraitZoom,
        portrait_pan={"x": payload.portraitPan.x, "y": payload.portraitPan.y},
        portrait_frame_area=(
            _to_portrait_area(payload.portraitFrameArea) if payload.portraitFrameArea else None
        ),
        portrait_face_area=(
            _to_portrait_area(payload.portraitFaceArea) if payload.portraitFaceArea else None
        ),
        # A selected profession starts at level 1, not ProfStats' default of
        # 0 - "none" (an unfilled slot) stays at 0 since there's nothing to
        # level. prime is set to prime_profession (see above) rather than
        # left at ProfStats' own "none" default, so every fresh Soul has a
        # real prime from the start regardless of whether it ends up with
        # one, two, or three professions - still player-changeable
        # afterward on the Stats page (see backend.players.
        # set_prime_profession), this is only the starting value.
        profession=ProfStats(
            profession_1=payload.profession1,
            level_1=1 if payload.profession1 != "none" else 0,
            profession_2=payload.profession2,
            level_2=1 if payload.profession2 != "none" else 0,
            profession_3=payload.profession3,
            level_3=1 if payload.profession3 != "none" else 0,
            prime=prime_profession,
        ),
        attr=AttributeStats(
            might=payload.attr.migh,
            agility=payload.attr.agil,
            endurance=payload.attr.endu,
            precision=payload.attr.prec,
            will=payload.attr.will,
            insight=payload.attr.insi,
            lore=payload.attr.lore,
            presence=payload.attr.pres,
        ),
    )

    async def create() -> Optional[bool]:
        # One transaction (backend.db.run_in_transaction): the character, its
        # blueprints, the starter kit and the slot's foraging pool are all
        # created, or none is - no half-made character, and two requests
        # can't both claim the slot's starter kit.
        # The soul slot: one the wallet has unlocked, as the welcome grid shows
        # it, and empty - read in here, so two requests can't both take it.
        # Without this any slot number would mint a fresh starter kit and
        # foraging pool.
        pc = await get_database().player_characters.find_one({"address": address}, {"characters": 1})
        problem = character_creation.slot_problem(
            payload.slotNumber,
            unlocked_slot_numbers(await get_stored_slots(address)),
            [entry.get("slotNumber") for entry in (pc or {}).get("characters", [])],
        )
        if problem:
            raise HTTPException(status_code=400, detail=problem)
        if await add_character(address, character) is None:
            return None

        # Blueprints are soulbound to the character but live in their own
        # collection (character_blueprints) rather than the character doc.
        if payload.selectedBlueprints:
            await get_database().character_blueprints.update_one(
                {"address": address, "characterId": character.id},
                {"$set": {"blueprints": list(payload.selectedBlueprints)}},
                upsert=True,
            )

        # Each soul slot gets its starter kit exactly once, ever - tracked by
        # slot number (not character id), so deleting this character and
        # recreating one in the same slot can never re-claim it. Without this,
        # a delete-and-recreate loop would mint resources for free. Blueprints
        # aren't gated by this at all (see above, unconditional) - they're
        # soulbound to whichever character is created, not a limited one-time
        # slot bonus the way raw materials are.
        # Raw materials go into the new character's home storage
        # (character_homes) - not the player's shared vault.
        if not await has_claimed_starter_kit(address, payload.slotNumber):
            await grant_home_starter_kit(address, character.id, dict(payload.selectedResources))
            await mark_starter_kit_claimed(address, payload.slotNumber)

        # The slot's one-time foraging pool (see backend.foraging) - created only
        # if this slot has never had one; a pool left by a deleted character is
        # inherited instead.
        await foraging.ensure_slot_pool(
            address, payload.slotNumber, [payload.profession1, payload.profession2, payload.profession3]
        )
        return True

    if await run_in_transaction(create) is None:
        raise HTTPException(status_code=404, detail="No player record found for this address")
    return await _player_after_commit(address)


async def _player_after_commit(address: str) -> dict:
    """The player for the answer to a write that has already committed.

    A failed read here must not report the write as failed: on 2026-12-06 a
    character was saved and the read after it hit an expired database login
    (Firestore code 391, which PyMongo's one re-login didn't get past), so the
    wizard said "Could not save" for a hero that existed and refused every
    retry as "slot taken". Two more tries a moment apart; if the read still
    fails, the answer is the bare player (the wizard reads only the status,
    and the next load shows everything).
    """
    for wait in (0.3, 1.0, None):
        try:
            return (await get_player(address)).to_dict()
        except PyMongoError:
            if wait is None:
                logging.getLogger(__name__).exception("Reading %s after a committed write failed", address)
                return {"address": address, "characters": []}
            await asyncio.sleep(wait)
    raise AssertionError("unreachable")


@player_router.delete("/me/characters/{character_id}", response_model=PlayerDataResponse)
async def delete_my_character(character_id: str, address: str = Depends(get_current_address)):
    """
    Permanently delete one of the caller's characters. Called from the
    character preview page's Delete button - there's no undo.
    """
    try:
        player = await delete_character(address, character_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No player record found for this address")

    return player.to_dict()


@player_router.patch("/me/characters/{character_id}/portrait")
async def update_my_character_portrait(
    character_id: str, payload: UpdatePortraitRequest, address: str = Depends(get_current_address)
):
    """
    Re-frame an existing character's portrait. Called from the standalone
    portrait editor opened by clicking a character's portrait on the
    character preview page (as opposed to the Soul Creation wizard, which
    sets these once at creation).
    """
    result = await update_character_portrait(
        address,
        character_id,
        portrait_url=payload.portraitUrl,
        portrait_zoom=payload.portraitZoom,
        portrait_pan={"x": payload.portraitPan.x, "y": payload.portraitPan.y},
        portrait_frame_area=payload.portraitFrameArea.model_dump() if payload.portraitFrameArea else None,
        portrait_face_area=payload.portraitFaceArea.model_dump() if payload.portraitFaceArea else None,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="No player record found for this address")

    return {"ok": True}


class SetPrimeProfessionRequest(BaseModel):
    """Which profession slot to mark as this character's prime profession."""

    slot: str = Field(..., description="'prof1' | 'prof2' | 'prof3' | 'none'")


@player_router.patch("/me/characters/{character_id}/profession/prime", response_model=PlayerDataResponse)
async def update_my_character_prime_profession(
    character_id: str, payload: SetPrimeProfessionRequest, address: str = Depends(get_current_address)
):
    """
    Marks one of a character's profession slots as its prime profession -
    the sole slot that receives final-item assembly-bonus XP on finishing a
    blueprint-gated item (see backend.players.finish_craft). Called from
    the Stats page's profession list.
    """
    try:
        player = await set_prime_profession(address, character_id, payload.slot)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if player is None:
        raise HTTPException(status_code=404, detail="No player record found for this address")

    return player.to_dict()


class SetInAdventureRequest(BaseModel):
    """Whether this character currently counts as out on an adventure."""

    inAdventure: bool = Field(..., description="True = away from the shared vault")
    reason: str = Field("stop", description="Why the adventure ended: 'stop' or 'run_away'")


@player_router.patch("/me/characters/{character_id}/in-adventure")
async def update_my_character_in_adventure(
    character_id: str, payload: SetInAdventureRequest, address: str = Depends(get_current_address)
):
    """
    Toggles Character.inAdventure. Lightweight — only flips the flag and
    the player_characters status summary; returns ``{"ok": true}`` so the
    frontend can patch its local state without a full player rebuild.
    """
    try:
        result = await set_in_adventure(address, character_id, payload.inAdventure, payload.reason)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if result is None:
        raise HTTPException(status_code=404, detail="No player record found for this address")

    return {"ok": True}


class SetRestingRequest(BaseModel):
    resting: bool = Field(..., description="True to start resting, False to stop")
    location: Optional[str] = Field(None, description="Rest location type (cave, forest, prairie, ruin, dungeon)")


@player_router.patch("/me/characters/{character_id}/resting")
async def update_my_character_resting(
    character_id: str, payload: SetRestingRequest, address: str = Depends(get_current_address)
):
    """Toggle resting state for a character currently in adventure."""
    result = await set_resting(address, character_id, payload.resting, payload.location)
    if result is None:
        raise HTTPException(status_code=400, detail="Character not found or not in adventure")
    return {"ok": True}


@player_router.get("/me/soul-slots")
async def get_my_soul_slots(
    force: bool = False, address: str = Depends(get_current_address)
):
    """
    Which soul-creation slots the caller's wallet has unlocked.

    Covers the fast checks only - NFT ownership and token balances. The star
    slots need every Grid Miner's metadata read from IPFS, which is far too
    slow to block the welcome page on, so they stay pending here and the
    client fetches /me/soul-slots/stars separately.

    `checked` is false when the lookup could not run at all (no Subscan key
    configured, or the API was unreachable). On a passive load the fast
    slots are just left as already stored in that case; on an explicit
    Reload (`force=true`) they reset to unearned instead, since the player
    asked for a fresh answer and none could be produced - see
    resolve_fast_slots for the full reasoning.

    Pass `?force=true` (the welcome page's Reload button) to bypass the
    one-in-thirty-three cache roll and re-check the wallet immediately, rather than
    waiting for a random login to happen to pick it.
    """
    try:
        state = await resolve_fast_slots(address, roll=0.0 if force else None, force=force)
    except Exception as e:
        print(f"[soul-slots] Lookup failed for {address}: {type(e).__name__}: {e}")
        state = {
            "unlocked": [1], "stars": None,
            "token_progress": [0.0] * len(TOKEN_SLOT_NUMBERS),
            "checked": False, "cached": False,
            "stars_pending": True,
        }

    return {
        "slots": [slot.to_dict() for slot in SOUL_SLOTS],
        "unlocked": state["unlocked"],
        "stars": state.get("stars"),
        # Percent of its required amount held, one entry per token slot
        # (5-8) in ascending order - drives the golden progress line drawn
        # along the bottom edge of each token slot's artwork.
        "tokenProgress": state.get("token_progress", [0.0] * len(TOKEN_SLOT_NUMBERS)),
        "checked": state["checked"],
        # Whether the slow star pass should run this request - on its own
        # cadence (see should_recheck_stars), not just "no count stored yet".
        # A stale-but-present count must not stop it from ever re-running.
        "starsPending": state.get("stars_pending", True),
        "starSlots": list(STAR_SLOT_NUMBERS),
    }


@player_router.get("/me/soul-slots/{slot_number}/starter-kit-claimed")
async def get_starter_kit_claimed(slot_number: int, address: str = Depends(get_current_address)):
    """
    Whether `slot_number` has already received its one-time
    character-creation starter resource kit (see backend.soul_slots -
    tracked by slot number, permanently, so deleting and recreating a
    character in the same slot can't re-claim it). Powers the Trappings
    page's warning that a resource pick won't actually be granted this time.
    """
    claimed = await has_claimed_starter_kit(address, slot_number)
    return {"claimed": claimed}


@player_router.get("/me/soul-slots/stars")
async def get_my_star_slots(address: str = Depends(get_current_address)):
    """
    Resolve the Grid Miner star slots for the caller.

    Deliberately a separate request: it walks one RPC call plus one IPFS
    document per owned miner, so it can take seconds. The client calls this
    after painting the grid and swaps the star slots in when it returns.
    """
    try:
        state = await resolve_star_slots(address)
    except Exception as e:
        print(f"[soul-slots] Star lookup failed for {address}: {type(e).__name__}: {e}")
        raise HTTPException(status_code=503, detail="Star lookup unavailable")

    return {
        "unlocked": state["unlocked"],
        "stars": state["stars"],
        "checked": True,
        "starSlots": list(STAR_SLOT_NUMBERS),
    }


@statistics_router.get("/active-players/count", response_model=ActivePlayerCountResponse)
async def get_active_player_count(address: str = Depends(get_current_address)):
    """
    Number of players online: an authenticated request within the last
    15 minutes (backend.active_players.ONLINE_WINDOW). Logged in only - the
    badge asks every few minutes while the tab is visible, and that request
    itself keeps the asking player online.
    """
    return ActivePlayerCountResponse(count=await count_online())


# ── Twine story cloud sync ──────────────────────────────────────────────


class TwinePassage(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    name: str
    text: str = ""
    tags: List[str] = []
    left: float = 0
    top: float = 0
    width: float = 100
    height: float = 100
    story: str = ""


class TwineStoryPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    storyId: str
    ifid: str = ""
    name: str = ""
    lastUpdate: str = ""
    storyData: dict = {}
    passages: List[TwinePassage] = []


@player_router.get("/me/twine-stories")
async def list_twine_stories(address: str = Depends(get_current_address)):
    """List all Twine stories for the authenticated user (metadata only, no passages)."""
    db = get_database()
    cursor = db.twine_stories.find(
        {"address": address},
        {"_id": 0, "address": 0, "passages": 0},
    )
    return [doc async for doc in cursor]


@player_router.get("/me/twine-stories/{story_id}")
async def get_twine_story(story_id: str, address: str = Depends(get_current_address)):
    """Get a single Twine story with passages."""
    db = get_database()
    doc = await db.twine_stories.find_one(
        {"address": address, "storyId": story_id},
        {"_id": 0, "address": 0},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found")
    return doc


@player_router.put("/me/twine-stories/{story_id}")
async def upsert_twine_story(
    story_id: str,
    payload: TwineStoryPayload,
    address: str = Depends(get_current_address),
):
    """Create or update a Twine story (full upsert).

    Submitting snapshots the story's text at that moment into twine_review, so
    saving the working copy afterward only changes the author's own copy and
    never affects the frozen review.
    """
    import json

    doc = payload.model_dump()
    doc["storyId"] = story_id
    doc["address"] = address
    doc["sizeBytes"] = len(json.dumps(doc, default=str).encode())

    db = get_database()
    await db.twine_stories.update_one(
        {"address": address, "storyId": story_id},
        {"$set": doc},
        upsert=True,
    )
    return {"ok": True, "storyId": story_id, "sizeBytes": doc["sizeBytes"]}


@player_router.delete("/me/twine-stories/{story_id}")
async def delete_twine_story(story_id: str, address: str = Depends(get_current_address)):
    """Delete a Twine story: the author's working copy (twine_stories) and its
    working images (create stage). A submission (twine_review, review stage)
    and a live story (twine_live, served stage) have copies of their own and
    are NOT touched here - a submission is deleted on the review page.
    """
    db = get_database()
    result = await db.twine_stories.delete_one(
        {"address": address, "storyId": story_id},
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Story not found")
    # After the database delete, best effort: images left behind are found by
    # scripts/cleanup_story_images.py once they are 30 days old.
    try:
        twine_images.delete_stage(address, twine_images.STAGE_CREATE, story_id)
    except Exception as exc:
        print(f"[delete story] working images not deleted for {address}/{story_id}: {type(exc).__name__}: {exc}")
    return {"ok": True, "storyId": story_id}


import re as _re

from backend.twine_graph import (  # noqa: E402 - shared with backend.adventures
    ENDING_EXAMPLE,
    LAST_RESORT_ENDING,
    _IMG_LINK_RE,
    _LINK_RE,
    _RESERVED_PASSAGES,
    TEST_CHARACTERS_PASSAGE,
    _extract_set_value,
    _link_target,
)
from backend import legend, story_paste, story_rules, test_characters  # noqa: E402

# The storyData fields a submission keeps (what the editor sends, see
# twinejs-integrated cloud-api.ts storyToPayload) plus the owner's wallet.
# Anything else a client puts there is dropped, so a submission carries no
# data the platform doesn't know - no story format of its own, for one.
_STORED_STORY_DATA = (
    "storyFormat", "storyFormatVersion", "startPassage", "stylesheet", "script",
    "tags", "tagColors", "snapToGrid", "zoom",
)


def _stored_story_data(story_data: dict, wallet: str) -> dict:
    """A submission's storyData: the known fields, and the owner's wallet."""
    kept = {key: story_data[key] for key in _STORED_STORY_DATA if key in (story_data or {})}
    kept["wallet"] = wallet
    return kept


# A quoted scene name inside a macro (<<goto "X">>, <<button "Go" "X">>,
# <<link "Go" "X">>, <<include "X">>) - checked for TestCharacters, which
# nothing may lead to.
_QUOTED_TEST_CHARACTERS_RE = _re.compile(
    rf"<<[^>]*?[\"']{TEST_CHARACTERS_PASSAGE}[\"']", _re.DOTALL
)


def _without_test_characters(passages: list) -> list:
    """The story's passages minus TestCharacters, the editor-only test party:
    what a submitted story is stored (and later played) with."""
    return [p for p in passages if p.get("name") != TEST_CHARACTERS_PASSAGE]

# Story-metadata variables the author must initialise in StoryInit (names without
# the leading $). These are author-provided, unlike the $char array / $lead which
# the server injects at adventure start. They are shown on the public review queue.
# The author sets them as $meta_<field> in StoryInit. The `meta_` prefix is kept on
# the stored/queue key too, so system metadata stays namespaced apart from the
# author's own story globals (a writer may use $durationWeeks for their own game).
_METADATA_FIELDS: List[str] = [
    "meta_title",
    "meta_description",
    "meta_author",
    "meta_maxCharNum",
    "meta_adventureTier",
    "meta_durationWeeks",
    "meta_access",
]

# Mandatory in-game variables the author must also set in StoryInit, but which are
# gameplay config rather than queue metadata (so they are required, not displayed).
_RUN_AWAY_VAR = "meta_allowRunAway"
_REQUIRED_GAME_VARS: List[str] = [
    _RUN_AWAY_VAR,  # and only to true (_check_twine_syntax)
]

# A practice story says so itself (decided 2026-12-11, docs/QUEST-AGENDA.md
# decision 4): `<<set $meta_quest to true>>` in StoryInit, true or false only,
# missing = false. Such a story is marked "Quest" in the Library, never goes
# live (approve), isn't its author's one free story (_story_store_problems) and
# never reaches the reviewers: once its 7 days of grace are over it is deleted
# (_sweep_quest_submissions). Real stories leave it out.
_QUEST_VAR = "meta_quest"


def _is_quest(passages: list) -> bool:
    return _extract_storyinit_metadata(passages, [_QUEST_VAR]).get(_QUEST_VAR) == "true"


# Everything StoryInit must initialise = displayed metadata + game vars.
_REQUIRED_VARS: List[str] = _METADATA_FIELDS + _REQUIRED_GAME_VARS

# Numeric metadata fields that must fall within an inclusive [min, max] range.
# Presence is already enforced via _REQUIRED_VARS; this additionally bounds the
# value so e.g. an out-of-scale adventure tier can't be submitted.
_NUMERIC_META_RANGES: dict = {
    "meta_maxCharNum": (1, 4),
    "meta_adventureTier": (1, 6),
    # The review page draws it as a bar of 4 weeks (DurationTube).
    "meta_durationWeeks": (1, 4),
}

# Metadata fields restricted to a fixed set of values.
#   meta_access: how players get runs of the story (see backend.adventures):
#     "free"  - unlimited, no run counter (foraging, gathering, ...)
#     "trial" - every player starts with 1 free run; buying adds 3
#     "paid"  - players start with 0 runs; buying adds 3
_ENUM_META_VALUES: dict = {
    "meta_access": ("free", "trial", "paid"),
}

# Free-text metadata fields that must carry some real content: at least one
# non-whitespace character. A single letter or digit is fine; only an empty or
# all-whitespace value is rejected.
_STRING_META_FIELDS: List[str] = [
    "meta_title",
    "meta_description",
    "meta_author",
]

# Every text metadata field, which must be written as a quoted string. Numeric
# and true/false fields (maxCharNum, adventureTier, durationWeeks, allowRunAway)
# are not in here - quoting those would turn them into text.
_QUOTED_META_FIELDS: List[str] = _STRING_META_FIELDS + list(_ENUM_META_VALUES)

# Optional metadata the author may set in StoryInit. These include PII (email,
# real name, wallet) and must never be exposed on the public review queue — they
# are stored separately for the gated reviewer UI only.
_PRIVATE_META_FIELDS: List[str] = [
    "msgForReviewer",
    "email",
    "realName",
    "fallbackEthWallet",
]

# Tags at least one passage must carry. Empty = not enforced yet.
_REQUIRED_TAGS: List[str] = []

# Twine's Story Stylesheet / Story JavaScript are stored as passages carrying
# these tags. They hold CSS/JS, not playable content, so they don't count as
# scenes.
_NONPLAYABLE_TAGS = {"stylesheet", "script"}

# URL schemes a link target might carry. A scene link must name another scene,
# never a URL, so any of these (or a protocol-relative "//" or a "www." host)
# marks the target as an external link and is rejected.
_URL_SCHEMES = (
    "http:",
    "https:",
    "ftp:",
    "ftps:",
    "mailto:",
    "tel:",
    "data:",
    "file:",
    "ws:",
    "wss:",
    "javascript:",
)


def _looks_like_url(target: str) -> bool:
    """True if a link target looks like a URL rather than a passage name."""
    t = target.strip()
    low = t.lower()

    return (
        "://" in t
        or t.startswith("//")
        or low.startswith(_URL_SCHEMES)
        or low.startswith("www.")
    )


def _validate_link_target(passage_name: str, target: str, name_set, errors: list):
    """Validate one resolved link target (from a [[link]] or image-link).

    Returns the target when it is a usable internal passage exit, else None
    after recording the appropriate error. Targets that look like URLs are
    rejected — the engine only navigates between scenes.
    """
    if not target:
        return None
    if _looks_like_url(target):
        errors.append(
            f"Passage '{passage_name}' links to external URL '{target}' — "
            "external links are not allowed"
        )
        return None
    if target not in name_set:
        errors.append(
            f"Passage '{passage_name}' links to '{target}' which does not exist"
        )
        return None
    return target


# A hotspot macro: <<area X Y W H [[link]]>> placing a clickable region on the
# passage image. X Y W H are fractions (0-1) of the image. The [[link]] inside
# is an ordinary link, so _LINK_RE/_link_target already resolve its target and
# count it as an outgoing edge; this only validates the geometry. Matched
# loosely (grab everything up to the closing >>) so malformed macros surface as
# errors rather than being silently ignored.
_AREA_RE = _re.compile(r"<<area\b(.*?)>>", _re.DOTALL)


def _check_area_macros(name: str, text: str, errors: list, warnings: list):
    """Every ``<<area>>`` hotspot macro has four numbers and a [[link]]. That
    the scene shows a picture and each area lies on it (0 to 1, past the edge
    only by the editor's rounding) is the story check's (story_rules
    _Scene.cmd_area), so the rules document's examples test it."""
    for match in _AREA_RE.finditer(text):
        body = match.group(1).strip()
        link = _re.search(r"\[\[.+?\]\]", body)

        if not link:
            errors.append(
                f"Passage '{name}': <<area>> hotspot is missing its [[link]] target"
            )
            continue

        coords = body[: link.start()].split()

        if len(coords) != 4:
            errors.append(
                f"Passage '{name}': <<area>> needs 4 numbers (x y width height) "
                "before its [[link]]"
            )
            continue

        try:
            [float(c) for c in coords]
        except ValueError:
            errors.append(
                f"Passage '{name}': <<area>> coordinates must be numbers between 0 and 1"
            )


# An image macro, up to its first `]`, capturing the source segment. Handles
# [img[src]], [img[src][link]] and [img[title|src]] — the source is the last
# pipe-delimited part. Opened the way SugarCube opens it: any letter case, with
# an optional alignment ([<img[...]], [>IMG[...]]).
_IMG_MACRO_RE = _re.compile(r"\[[<>]?img\[([^\[\]]+?)\]", _re.IGNORECASE)

# Images come only from the story's own uploads: a plain file name and one of
# the extensions an upload gets (twine_images._ALLOWED_CONTENT_TYPES) - no
# folder, web address, data: URI or variable. Besides keeping everything in the
# story's image list, this keeps the source harmless: SugarCube runs an image
# source that isn't a scene name as JavaScript (Wikifier.helpers.evalText), and
# a name like this can only read a value, never call anything.
_IMAGE_FILENAME_RE = _re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\.(?:webp|png|jpg)")
# An image source that names a place outside the story (refused outright).
_IMAGE_OUTSIDE_RE = _re.compile(r"^\s*(?://|[A-Za-z][A-Za-z0-9+.-]*:)")
# Other ways a scene or the stylesheet could show a picture from elsewhere:
# HTML media tags (not <<link>> or a left-aligned [<img[...]]), src-like attributes, CSS url() and @import.
_FOREIGN_IMAGE_RE = _re.compile(
    r"(?<![<\[])<\s*(?:img|image|picture|source|svg|video|audio|iframe|object|embed|link)\b"
    r"|\b(?:src|srcset|poster|background)\s*="
    r"|\burl\s*\("
    r"|@import\b",
    _re.IGNORECASE,
)


def _image_rule_errors(passages, warnings: Optional[list] = None) -> list:
    """Every image must be one of the story's uploads, named plainly.

    [img[...]] takes only a file name like gate.webp - no tooltip (SugarCube
    runs it as JavaScript too), folder, address or variable; nothing else may
    load a picture (HTML tags, CSS url()), and no scene may stand in for an
    image (the Twine.image tag makes a scene's text the image source). That
    each name was really uploaded is checked on submit
    (submit_twine_story_for_review). TestCharacters is skipped: it is removed
    on submit.

    Returns the refusals (anything from outside the story). A tooltip or a
    name SugarCube would work out as code goes to `warnings` instead, as a
    CODE warning (the story waits), when a list is given.
    """
    errors: list = []

    def code_warning(name: str, message: str) -> None:
        if warnings is None:
            errors.append(f"Passage '{name}': {message}")
        else:
            warnings.append(story_rules.finding(f"Passage '{name}'", None, story_rules.CODE, message))

    for p in passages:
        name = p.get("name", "")
        if name == TEST_CHARACTERS_PASSAGE:
            continue
        text = p.get("text", "")
        if any(str(t).lower() == "twine.image" for t in (p.get("tags") or [])):
            errors.append(
                f"Passage '{name}' is tagged Twine.image - images come only from the "
                "story's Images list (upload them there)"
            )
        for m in _IMG_MACRO_RE.finditer(text):
            inner = m.group(1).strip()
            if _IMAGE_OUTSIDE_RE.search(inner.split("|")[-1]):
                errors.append(
                    f"Passage '{name}': image '{inner}' loads from outside the story - "
                    "images come only from the story's Images list, like [img[gate.webp]]"
                )
                continue
            if "|" in inner:
                code_warning(
                    name,
                    f"image '{inner}' has a tooltip (text|file), which SugarCube runs as code - "
                    f"write only the file name, like [img[{inner.split('|')[-1].strip()}]]",
                )
                continue
            if not _IMAGE_FILENAME_RE.fullmatch(inner):
                code_warning(
                    name,
                    f"image '{inner}' must be a plain file name from the story's Images list, "
                    "like [img[gate.webp]] - no folders or variables, ending in .webp, .png or .jpg",
                )
        for m in _FOREIGN_IMAGE_RE.finditer(text):
            errors.append(
                f"Passage '{name}': '{m.group(0).strip()}' could load a picture from "
                "outside the story - show images only as [img[file]] from the Images list"
            )
    return errors

def _collect_image_refs(passages) -> set:
    """Bare image filenames referenced by [img[...]] across all passages.

    External references (http(s):// or data:) are skipped — they aren't stored
    in the story's image bucket, so they can't be validated against it.
    """
    refs: set = set()

    for p in passages:
        for match in _IMG_MACRO_RE.finditer(p.get("text", "")):
            src = match.group(1).split("|")[-1].strip()

            if not src or _re.match(r"^(https?:)?//", src) or src.startswith("data:"):
                continue

            refs.add(src)

    return refs


async def _other_free_story(db, address: str, story_id: str) -> Optional[dict]:
    """Another story of this author's already in the queue as free, if any.

    Each author may have one free story ($meta_access 'free'). Resubmitting that
    same story is fine; a rejected story leaves the queue (twine_rejected), so it
    doesn't count. Stories without $meta_access count as paid. A practice story
    ($meta_quest true, `quest` on its entry) is never the free story.
    """
    cursor = db.twine_review.find(
        {
            "address": address,
            "storyId": {"$ne": story_id},
            "metadata.meta_access": "free",
        },
        {"storyId": 1, "name": 1, "metadata.meta_title": 1, "quest": 1},
    )
    async for doc in cursor:
        if not doc.get("quest"):
            return doc
    return None


def _story_cover(passages) -> Optional[str]:
    """The story's cover image: the filename of the [img[...]] in StoryInit.

    Shown with the title and description wherever the story is listed. None if
    StoryInit has no image (or only an external one): the cover is optional
    (the submit check allows at most one), and a story without one gets the
    platform's own in the lists.
    """
    story_init = next((p for p in passages if p.get("name") == "StoryInit"), None)
    if not story_init:
        return None
    for match in _IMG_MACRO_RE.finditer(story_init.get("text", "")):
        src = match.group(1).split("|")[-1].strip()
        if src and not _re.match(r"^(https?:)?//", src) and not src.startswith("data:"):
            return src
    return None


def _extract_storyinit_metadata(passages: list, fields: List[str]) -> dict:
    """Pull the given StoryInit `<<set>>` variables into a plain dict."""
    story_init = next((p for p in passages if p.get("name") == "StoryInit"), None)
    if not story_init:
        return {}
    text = story_init.get("text", "")
    out = {}
    for field in fields:
        value = _extract_set_value(text, field)
        if value is not None:
            # Keep the full variable name (incl. the meta_ prefix) as the key. The
            # prefix namespaces system metadata away from the author's own story
            # globals, so a writer can still use e.g. $durationWeeks freely without
            # it being mistaken for $meta_durationWeeks.
            out[field] = value
    return out


def _count_playable_scenes(passages: list) -> int:
    """Count real, player-facing story scenes.

    Excludes template/engine passages that aren't playable content: StoryInit,
    LastResort, every reserved special passage (PassageHeader, StoryMenu, …),
    and the Story Stylesheet / Story JavaScript nodes (tagged stylesheet/script),
    and the editor-only TestCharacters.
    """
    nonplayable_names = _RESERVED_PASSAGES | {"LastResort", TEST_CHARACTERS_PASSAGE}
    count = 0
    for p in passages:
        if p.get("name", "") in nonplayable_names:
            continue
        if any(t in _NONPLAYABLE_TAGS for t in (p.get("tags") or [])):
            continue
        count += 1
    return count


def _twine_tags(doc: dict) -> list:
    """Twine's own story tags and scene tags, distinct and sorted - only to
    point a story that still carries its genre there to $meta_genres, which
    replaced them (since 2026-11-26). The engine's stylesheet/script tags are
    left out.
    """
    tags: set = set()
    story_level = (doc.get("storyData") or {}).get("tags") or doc.get("tags") or []
    for t in story_level:
        if t and t not in _NONPLAYABLE_TAGS:
            tags.add(t)
    for p in (doc.get("passages") or []):
        for t in (p.get("tags") or []):
            if t and t not in _NONPLAYABLE_TAGS:
                tags.add(t)
    return sorted(tags)


_STORY_DATA_TEXT = ("storyFormat", "storyFormatVersion", "startPassage", "stylesheet", "script")


def _story_shape_problems(doc: dict) -> List[str]:
    """What the editor never sends: a name that isn't plain words, and story
    fields of the wrong kind. Checked before anything else, so the rest of the
    check and the editor's publish code (which joins the tags and so on) only
    see the right kinds - a list where text belongs passes `or ""` here but is
    a truthy object in the editor."""
    problems: List[str] = []
    name_problem = story_rules.story_name_problem(doc.get("name"))
    if name_problem:
        problems.append(name_problem)
    data = doc.get("storyData")
    if not isinstance(data, dict):
        return problems + ["The story data must be an object"]
    for key in _STORY_DATA_TEXT:
        if data.get(key) is not None and not isinstance(data[key], str):
            problems.append(f"The story's {key} must be text")
    tags = data.get("tags")
    if tags is not None and not (isinstance(tags, list) and all(isinstance(t, str) for t in tags)):
        problems.append("The story's tags must be a list of words")
    colors = data.get("tagColors")
    if colors is not None and not (
        isinstance(colors, dict) and all(isinstance(v, str) for v in colors.values())
    ):
        problems.append("The story's tag colours must map tag names to colour names")
    zoom = data.get("zoom")
    if zoom is not None and (isinstance(zoom, bool) or not isinstance(zoom, (int, float))):
        problems.append("The story's zoom must be a number")
    if data.get("snapToGrid") is not None and not isinstance(data["snapToGrid"], bool):
        problems.append("The story's snapToGrid must be true or false")
    # The editor writes a passage's tags as one space-separated attribute and
    # SugarCube splits it again, so one tag "x widget" would reach SugarCube
    # as a widget passage that the check took for an ordinary tag.
    spaced = sorted({
        str(t) for t in [*(tags if isinstance(tags, list) else []),
                         *(t for p in doc.get("passages") or [] for t in (p.get("tags") or []))]
        if not isinstance(t, str) or any(ch.isspace() for ch in t)
    })
    if spaced:
        problems.append(
            "Tags are single words without spaces (found "
            + ", ".join(f"'{t}'" for t in spaced) + ")"
        )
    return problems


def _ending_placement_errors(endings: dict, retreat: set, both: set) -> List[str]:
    """Where each $isEnding value may be set: "lastresort" only in LastResort
    (checked by the caller); the Retreat story ends only in failures (running
    away is a failure, counted with the main story's). `endings` is
    story_rules' scene -> values, `retreat` the Retreat story's scenes, `both`
    the scenes in both stories (reported on their own)."""
    errors: List[str] = []
    for name, values in sorted(endings.items()):
        if name == "LastResort":
            continue
        kinds = {story_rules.ending_kind(v) for v in values}
        if story_rules.LASTRESORT in kinds:
            errors.append(
                f'Passage \'{name}\' sets $isEnding to "lastresort" — only LastResort does '
                "(the engine sends a run there when it fails)"
            )
        if name in both:
            continue
        if name in retreat and story_rules.SUCCESS in kinds:
            errors.append(
                f"Passage '{name}' is an ending of the Retreat story — running away is a failure, so it sets "
                '"failure" or a named one, like <<set $isEnding to "failure:fled_the_crypt">>'
            )
    return errors


def _ending_declaration_problems(endings: dict, declared) -> tuple:
    """(errors, notes): every success and failure a scene sets is listed in
    $meta_endings (story_rules' `declared_endings`, None when StoryInit has
    none); a listed ending no scene sets is a note."""
    ended = {
        v for values in endings.values() for v in values
        if story_rules.ending_kind(v) in story_rules.RECORDED_KINDS
    }
    if declared is None:
        if not ended:
            return [], []
        return [
            "StoryInit must list every success and failure ending in $meta_endings, "
            f"like {story_rules.ENDINGS_EXAMPLE}"
        ], []
    errors: List[str] = []
    for name, values in sorted(endings.items()):
        for value in dict.fromkeys(values):
            if value in ended and value not in declared:
                errors.append(
                    f'Passage \'{name}\' ends with "{value}", which the $meta_endings list in StoryInit '
                    "doesn't hold — add it there"
                )
    notes = [
        story_rules.finding(
            "Passage 'StoryInit'", None, story_rules.NOTE,
            f'$meta_endings lists "{tag}", but no scene ends with it',
        )
        for tag in declared if tag not in ended
    ]
    return errors, notes


def _check_twine_syntax(doc: dict) -> dict:
    """Run syntax checks on a saved Twine story document.

    Returns {"errors", "warnings", "findings", "hasCode", "held", ...}.
    Errors refuse the submit. Warnings still allow it: `findings` holds them
    as {place, line, kind, message} (story_rules.finding), `warnings` the same
    as lines of text. `held` when one of them makes the story wait - it can't
    be approved until there are rules for it - and `hasCode` when the story
    has its own JavaScript or something the check reads as code
    (docs/STORY-RULES.md "How the check decides"). `doc` carries the story's
    name: it is checked too (story_rules.story_name_problem).
    """
    errors: List[str] = []
    warnings: List[str] = []
    shape = _story_shape_problems(doc)
    if shape:
        return _check_result(shape, [])
    story_data = doc.get("storyData", {})
    start_passage = story_data.get("startPassage", "")
    # Widgets, <<include>>, PassageHeader and PassageFooter pasted in first
    # (backend/story_paste.py): the check reads the story as it is played.
    pasted = story_paste.paste_story(doc.get("passages", []), start_passage)
    passages = pasted.passages

    # The platform's own SugarCube only: the editor and the engine run it, and
    # a story can't ask for any other format.
    format_problem = story_rules.format_error(story_data)
    if format_problem:
        errors.append(format_problem)

    if not passages:
        errors.append("Story has no passages")
        return _check_result(errors, [])

    passage_names = [p.get("name", "") for p in passages]
    name_set = set(passage_names)
    passage_ids = {p.get("id", "") for p in passages}
    by_name = {p.get("name", ""): p for p in passages}

    # Duplicate passage names — links become ambiguous.
    seen: set = set()
    for n in passage_names:
        if n in seen:
            errors.append(f"Duplicate passage name '{n}' — names must be unique")
        seen.add(n)

    # Start passage must be set and resolve to a real passage.
    if not start_passage:
        errors.append("No start passage is set for the story")
    elif start_passage not in passage_ids:
        errors.append(f"Start passage ID '{start_passage}' does not match any passage")

    # Required template passages. StoryInit is startup code; LastResort is the
    # fault-recovery scene the engine routes to when a scene link is broken or
    # missing, so the player can always exit gracefully; Retreat is the
    # always-available voluntary-exit scene. (Retreat is an ordinary reachable
    # scene, so the normal structural rules below also apply to it.)
    for required in ("StoryInit", "LastResort", "Retreat"):
        if required not in name_set:
            errors.append(f"Missing required '{required}' passage")

    # Required $variables must be initialised in StoryInit.
    story_init = by_name.get("StoryInit")
    if story_init and _REQUIRED_VARS:
        init_text = story_init.get("text", "")
        for var in _REQUIRED_VARS:
            if not _re.search(rf"<<set\s+\${_re.escape(var)}\b", init_text):
                errors.append(f"StoryInit must initialise ${var} (e.g. <<set ${var} to ...>>)")

        # Bound the numeric metadata fields that carry a valid range. Only checked
        # when the field is present (absence is already reported above) and parses
        # as a whole number.
        for var, (lo, hi) in _NUMERIC_META_RANGES.items():
            value = _extract_set_value(init_text, var)
            if value is None:
                continue
            if not isinstance(value, int) or isinstance(value, bool) or not (lo <= value <= hi):
                errors.append(
                    f"${var} must be a whole number from {lo} to {hi} (got {value!r})"
                )

        # Text metadata must be a quoted string ('...' or "..."). Unquoted,
        # SugarCube evaluates the value as JavaScript: a bare word is an
        # undefined variable and StoryInit fails when played ("trial is not
        # defined"), even when the text itself would be valid.
        unquoted: set = set()
        for var in _QUOTED_META_FIELDS:
            m = _re.search(
                rf"<<set\s+\${_re.escape(var)}(?:\s+to\s+|\s*=(?!=)\s*)(.+?)>>", init_text, _re.DOTALL
            )
            if not m:
                continue  # missing is reported above
            raw = m.group(1).strip()
            if not (len(raw) >= 2 and raw[0] in ("'", '"') and raw[-1] == raw[0]):
                unquoted.add(var)
                errors.append(
                    f"${var} must be a quoted string, e.g. <<set ${var} to 'text'>> "
                    f"or \"text\" (got {raw})"
                )

        for var, allowed in _ENUM_META_VALUES.items():
            value = _extract_set_value(init_text, var)
            if value is None or var in unquoted:
                continue
            if value not in allowed:
                choices = ", ".join(f'"{a}"' for a in allowed)
                errors.append(f"${var} must be one of {choices} (got {value!r})")

        # Every adventure starts with the Run away button offered (decided
        # 2026-11-25): StoryInit sets $meta_allowRunAway to true, and only to
        # true. A scene may still switch it off (an ambush) and on again.
        for raw in _re.findall(
            rf"<<set\s+\${_re.escape(_RUN_AWAY_VAR)}\b\s*(.*?)>>", init_text, _re.DOTALL
        ):
            if not _re.fullmatch(r"(?:to\s+|=\s*)true", raw.strip()):
                errors.append(
                    f"StoryInit must set ${_RUN_AWAY_VAR} to true - every adventure starts with "
                    f"the Run away button; a scene may switch it off later "
                    f"(got <<set ${_RUN_AWAY_VAR} {raw.strip()}>>)"
                )

        # A practice story: true or false, nothing else (missing = false).
        for raw in _re.findall(rf"<<set\s+\${_QUEST_VAR}\b\s*(.*?)>>", init_text, _re.DOTALL):
            if not _re.fullmatch(r"(?:to\s+|=\s*)(?:true|false)", raw.strip()):
                errors.append(
                    f"${_QUEST_VAR} is true for a practice story and false (or left out) for a real one "
                    f"(got <<set ${_QUEST_VAR} {raw.strip()}>>)"
                )

        # Free-text fields must hold some content: at least one non-whitespace
        # character (a single letter or digit is fine; blank/space-only is not).
        for var in _STRING_META_FIELDS:
            value = _extract_set_value(init_text, var)
            if value is None or var in unquoted:
                continue
            # A quoted string must have at least one non-whitespace character.
            if not (isinstance(value, str) and value.strip()):
                errors.append(
                    f"${var} must be non-empty text (not only spaces) (got {value!r})"
                )
            elif var == "meta_title":
                # The title players see: letters, digits, spaces and - ? ! & ', at most 80 characters.
                problem = story_rules.story_title_problem(value)
                if problem:
                    errors.append(problem)

    # Required tags must appear on at least one passage.
    for tag in _REQUIRED_TAGS:
        if not any(tag in (p.get("tags") or []) for p in passages):
            errors.append(f"No passage carries the required tag '{tag}'")

    # What each scene may contain (docs/STORY-RULES.md): an allow-list read
    # without running anything - SugarCube would run much of it as code. Also
    # the Story JavaScript: handed in, it makes the story wait. Run before the
    # structure rules, which need to know the scenes the check can't fully read.
    story_data = doc.get("storyData") or {}
    rules = story_rules.check_story(passages, story_data, pasted.sources)
    for scene, line, kind, message in pasted.findings:
        if kind == story_rules.BLOCK:
            errors.append(message)
            continue
        rules.warnings.append(story_rules.finding(f"Passage '{scene}'", line, kind, message))
        if kind in story_rules.HOLDING_KINDS:
            rules.waiting.add(scene)

    # The story's genres, so players can find it: $meta_genres in StoryInit,
    # 1 to 5 from the genre list (backend/story_genres.py). Twine's story tags
    # and scene tags are no longer read (since 2026-11-26); a list that is
    # there but refused is reported by the story check itself.
    if rules.genres is None and not rules.genres_seen:
        old_tags = [t for t in _twine_tags(doc) if story_genres.is_genre(t)]
        init_text = (by_name.get("StoryInit") or {}).get("text", "")
        hint = ""
        if _re.search(r"\$meta_genre\b", init_text):
            hint = " ($meta_genre needs an s: $meta_genres)"
        elif old_tags:
            hint = f" (Twine's story tags, such as '{old_tags[0]}', aren't read any more)"
        errors.append(
            "StoryInit must list the story's genres, 1 to 5 from the Story Tags list in the "
            f"Library, like {story_rules.GENRES_EXAMPLE}" + hint
        )
    findings: list = []  # warnings worked out here, besides rules.warnings
    non_scenes = {
        p.get("name", "") for p in passages
        if p.get("name", "") in story_rules.REFUSED_PASSAGES
        or any(str(t).lower() in story_rules.NON_SCENE_TAGS for t in (p.get("tags") or []))
    }

    # The editor keeps the Story Stylesheet and Story JavaScript in storyData,
    # not as passages (an imported .twee may still carry them as tagged
    # passages, which the passage checks cover).
    errors.extend(_image_rule_errors(
        list(passages) + [{"name": "Story Stylesheet", "text": story_data.get("stylesheet") or ""}],
        findings,
    ))

    # Build the link graph while validating each passage.
    outgoing: dict = {}

    for p in passages:
        name = p.get("name", "")
        text = p.get("text", "")
        is_reserved = name in _RESERVED_PASSAGES

        # TestCharacters is data for the editor's Test, not a scene: it has no
        # links, needs no ending and is removed on submit. Nothing may lead to
        # it (checked below, for links and for quoted names in macros).
        if name == TEST_CHARACTERS_PASSAGE:
            outgoing[name] = []
            continue
        # A refused or not-yet-played special scene or scene tag (widget,
        # script, stylesheet, media, PassageHeader...) isn't a scene: the story
        # rules report it once, without structural noise.
        if name in non_scenes:
            outgoing[name] = []
            continue
        if _QUOTED_TEST_CHARACTERS_RE.search(text):
            errors.append(
                f"Passage '{name}' leads to {TEST_CHARACTERS_PASSAGE} — it only holds the "
                "test characters for the editor and is removed on submit, so no scene may lead to it"
            )

        # Validate hotspot geometry; the [[links]] inside are checked below.
        _check_area_macros(name, text, errors, warnings)

        targets = []
        for body in _LINK_RE.findall(text):
            target = _validate_link_target(name, _link_target(body), name_set, errors)
            if target:
                targets.append(target)

        # Image-link macros [img[src][passage]] navigate like a link when
        # clicked, so the destination must exist and counts as an outgoing edge
        # (the scene is not a dead end).
        for body in _IMG_LINK_RE.findall(text):
            target = _validate_link_target(name, _link_target(body), name_set, errors)
            if target:
                targets.append(target)

        # Ways on that commands write: a button's quoted destination, <<goto>>
        # in a button or link, every scene of a random jump. A scene whose only
        # exit is such a button isn't a dead end. (A missing scene is reported
        # by the story check below.)
        for target in story_rules.macro_exits(name, text):
            if target in name_set and target not in targets:
                targets.append(target)

        outgoing[name] = targets

        # StoryInit is startup code: it must not navigate (nor end the story,
        # which the story check refuses).
        if name == "StoryInit":
            if targets:
                errors.append("StoryInit must not have outgoing links")
            # The story's cover, optional (since 2026-11-25): at most one
            # uploaded image, shown with the title and description wherever the
            # story is listed; without one the platform shows its own. Players
            # never see StoryInit, so a second image there is a mistake. (That it
            # was really uploaded is checked on submit, with every other [img[...]].)
            covers = [
                m.group(1).split("|")[-1].strip() for m in _IMG_MACRO_RE.finditer(text)
            ]
            if len(covers) > 1:
                errors.append(
                    "StoryInit holds at most one image, the story's cover, found "
                    + ", ".join(f"'{c}'" for c in covers)
                )
            # A web address or other bad name is reported by _image_rule_errors.
            continue

        # LastResort is the fault-recovery scene. Its own rule (it sets
        # "lastresort") is checked with the endings below; it is exempt from the
        # normal ending/terminal rules so it isn't required to be a counted ending.
        if name == "LastResort":
            continue

        # Other reserved passages are exempt from the structural rules below.
        if is_reserved:
            continue

        if not text.strip():
            warnings.append(f"Passage '{name}' is empty")

        # A terminal (link-less) node must declare itself an ending. In a scene
        # the check can't fully read, a way on may hide in what it can't read:
        # then a warning (the scene waits anyway).
        if not targets and name not in rules.ending_scenes:
            if name in rules.waiting:
                findings.append(story_rules.finding(
                    f"Passage '{name}'", None, story_rules.UNSUPPORTED,
                    "has no way on the check can read and doesn't set $isEnding - "
                    "every scene leads on or ends the story",
                ))
            else:
                errors.append(
                    f"Passage '{name}' has no outgoing links and doesn't set $isEnding — "
                    f"all final nodes must be marked as endings, like {ENDING_EXAMPLE}"
                )

        # An ending is terminal: a node that still routes onward cannot be one.
        if targets and name in rules.ending_scenes:
            errors.append(
                f"Passage '{name}' is marked as an ending but has outgoing links — "
                "remove its <<set $isEnding>> (an ending scene must be a dead end)"
            )

    # Run away is switched off only for single scenes (the user, 2026-12-10):
    # the engine sets $meta_allowRunAway back to true as each scene starts,
    # and no scene that switches it off leads to another that does (itself
    # included), so even an endless ring lets a player leave by the next scene.
    for name in sorted(rules.run_away_locked):
        for target in outgoing.get(name, []):
            if target in rules.run_away_locked:
                where = "back to itself" if target == name else f"to '{target}', which switches it off too"
                errors.append(
                    f"Passage '{name}' switches Run away off and leads {where} - Run away is switched off "
                    "only for single scenes, so the next scene always offers it again"
                )

    # --- Graph structure: Start story, Retreat story, isolated LastResort -----
    #
    # The playable content is two INDEPENDENT scene graphs: the main story rooted
    # at the start passage, and the Retreat story rooted at "Retreat" (the
    # voluntary-exit adventure the engine offers on every scene). They must not
    # interconnect; each must be internally reachable and reach at least one
    # ending. LastResort is a single isolated fault-recovery node.

    # Incoming edges, to police nodes that must have none.
    incoming: dict = {}
    for src, tgts in outgoing.items():
        for tgt in tgts:
            incoming.setdefault(tgt, set()).add(src)

    def reachable_from(root: str) -> set:
        """Scenes reachable by following links from root (root included)."""
        seen: set = set()
        stack = [root]
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            stack.extend(outgoing.get(current, []))
        return seen

    def graph_has_ending(nodes: set) -> bool:
        """True if any scene in the set is a dead end marked as an ending."""
        return any(n in rules.ending_scenes and not outgoing.get(n) for n in nodes)

    # LastResort is standalone: it links nowhere and nothing links to it.
    if "LastResort" in name_set:
        if outgoing.get("LastResort"):
            errors.append(
                "LastResort must not have outgoing links — it is a standalone "
                "fault-recovery scene"
            )
        if incoming.get("LastResort"):
            errors.append(
                "Nothing may link to LastResort — the engine routes to it on a "
                "fault; it is not a story destination"
            )

    # Retreat is opened only by the platform's Run away button (in the in-game
    # settings): no scene may lead to it, not even one of its own story, so
    # running away is always that one click and counted once
    # (adventures._count_run_away).
    for src in sorted(incoming.get("Retreat", ())):
        errors.append(
            f"Passage '{src}' leads to Retreat — only the Run away button opens it, "
            "so no scene may lead there"
        )

    # TestCharacters is editor-only test data: no scene may link to it.
    for src in sorted(incoming.get(TEST_CHARACTERS_PASSAGE, ())):
        errors.append(
            f"Passage '{src}' leads to {TEST_CHARACTERS_PASSAGE} — it only holds the "
            "test characters for the editor and is removed on submit, so no scene may lead to it"
        )

    # (A scene in one graph linking into the other is caught by the independence
    # check below, so links WITHIN a graph — including a scene looping back to
    # its own Start or Retreat root — are fine.)

    # Resolve the start passage's name.
    start_name = ""
    for p in passages:
        if p.get("id", "") == start_passage:
            start_name = p.get("name", "")
            break

    start_reachable = reachable_from(start_name) if start_name else set()
    retreat_reachable = (
        reachable_from("Retreat") if "Retreat" in name_set else set()
    )

    # Each story must reach at least one ending (a dead end that sets $isEnding).
    # Past a scene the check can't fully read it can't follow the story: then
    # a missing ending is a warning (the story waits anyway).
    def no_ending(reachable: set, message: str) -> None:
        if reachable & rules.waiting:
            findings.append(story_rules.finding(
                "Story", None, story_rules.UNSUPPORTED,
                message + " (the check can't follow every way on, so it may be hidden there)",
            ))
        else:
            errors.append(message)

    if start_name and not graph_has_ending(start_reachable):
        no_ending(
            start_reachable,
            "The main story has no ending — at least one scene reachable from the "
            f"start passage must be a dead end that sets $isEnding, like {ENDING_EXAMPLE}",
        )
    if "Retreat" in name_set and not graph_has_ending(retreat_reachable):
        no_ending(
            retreat_reachable,
            "The Retreat story has no ending — at least one scene reachable from "
            'Retreat must be a dead end with <<set $isEnding to "failure">> (running away is a failure)',
        )

    # The two stories must be completely independent — no scene in both graphs.
    overlap = sorted(start_reachable & retreat_reachable)
    if overlap:
        errors.append(
            "The main story and the Retreat story must be independent graphs, but "
            "these scenes are reachable from both: "
            + ", ".join(f"'{n}'" for n in overlap)
        )

    # How each ending ends (docs/STORY-RULES.md "Endings"): LastResort, and
    # only LastResort, sets "lastresort"; the Retreat story ends only in
    # failures; the main story in "success" or "failure", at least one of them
    # a success; and every success and failure is listed in $meta_endings. Scenes in both graphs are reported above.
    errors.extend(_ending_placement_errors(rules.endings, retreat_reachable, set(overlap)))
    if "LastResort" in name_set:
        last = rules.endings.get("LastResort", [])
        if not last or any(v != story_rules.LASTRESORT for v in last):
            errors.append(
                f"LastResort must contain {LAST_RESORT_ENDING} — a fault must not count as a playthrough"
            )
    main_values = [
        v for n in start_reachable - set(overlap)
        if n in rules.endings and not outgoing.get(n)
        for v in rules.endings[n]
    ]
    if main_values and not any(story_rules.ending_kind(v) == story_rules.SUCCESS for v in main_values):
        no_ending(
            start_reachable,
            'The main story has no success ending — at least one of its endings sets $isEnding to '
            '"success" (a name may follow, like "success:dragon_slain")',
        )
    declared_errors, declared_notes = _ending_declaration_problems(rules.endings, rules.declared_endings)
    errors.extend(declared_errors)
    findings.extend(declared_notes)

    # Any playable scene reached by neither root is detached (advisory) - when
    # the check can follow every way on. Past a scene it can't fully read it
    # can't tell, and the story waits anyway.
    followed = not ((start_reachable | retreat_reachable) & rules.waiting)
    for name in passage_names:
        if (
            not followed
            or name in _RESERVED_PASSAGES
            or name in non_scenes
            or name in ("LastResort", "Retreat", TEST_CHARACTERS_PASSAGE)
            or name in start_reachable
            or name in retreat_reachable
        ):
            continue
        warnings.append(
            f"Passage '{name}' is unreachable from the start passage or Retreat"
        )

    errors.extend(rules.errors)

    # The test party: checked like real characters, then stored with the
    # submission (testCharacters) instead of as a scene.
    test_scene = by_name.get(TEST_CHARACTERS_PASSAGE)
    max_chars = _extract_set_value((story_init or {}).get("text", ""), "meta_maxCharNum")
    party, party_errors = test_characters.read_party(
        test_scene.get("text", "") if test_scene else None, max_chars
    )
    errors.extend(party_errors)

    notes = [story_rules.finding("", None, story_rules.NOTE, w) for w in warnings]
    return _check_result(
        errors, rules.warnings + findings + notes, has_code=rules.has_code,
        testCharacters=party, legendPoints=rules.legend_points,
    )


def _played_story(passages: list, story_data: dict) -> story_paste.Pasted:
    """The story as players play it: widgets, includes, PassageHeader and
    PassageFooter pasted in (backend/story_paste.py), as the check read it."""
    return story_paste.paste_story(passages, (story_data or {}).get("startPassage", ""))


def _check_result(errors: list, findings: list, has_code: bool = False, **extra) -> dict:
    """_check_twine_syntax's answer from its refusals and warnings."""
    return {
        "errors": errors,
        "warnings": [story_rules.finding_text(w) for w in findings],
        "findings": findings,
        "hasCode": has_code or any(w["kind"] == story_rules.CODE for w in findings),
        "held": any(w["kind"] in story_rules.HOLDING_KINDS for w in findings),
        **extra,
    }


_WAITS_SUMMARY = (
    "This story waits: it uses JavaScript or something the platform can't play yet "
    "(marked below), so it can't go live until there are rules for that - expect a long review."
)


def _warning_lines(result: dict) -> List[str]:
    """The warnings as the editor shows them after a submit or a Save review:
    what makes the story wait first, under a line that says so."""
    findings = result.get("findings") or []
    holding = [w for w in findings if w["kind"] in story_rules.HOLDING_KINDS]
    others = [w for w in findings if w["kind"] not in story_rules.HOLDING_KINDS]
    lines = [story_rules.finding_text(w) for w in holding + others]
    return ([_WAITS_SUMMARY] if holding else []) + lines


# How long a submission stays open for resubmission. Must match REVIEW_WINDOW_MS
# in app/library/page.tsx, which shows the countdown.
_REVIEW_WINDOW = timedelta(days=7)


def _review_window_closed(review_doc: Optional[dict], now: datetime) -> bool:
    """True once a submitted story's 7-day window has run out.

    Until then the author may resubmit (which restarts the window). After it, the
    frozen snapshot waits for review and must not be overwritten. The window is
    anchored on lastUpdate (refreshed on every submit), falling back to
    submittedAt for older entries; an entry with neither is never locked.
    """
    if not review_doc or review_doc.get("status") != "submitted":
        return False
    anchor = review_doc.get("lastUpdate") or review_doc.get("submittedAt")
    if not anchor:
        return False
    try:
        started = datetime.fromisoformat(anchor)
    except (TypeError, ValueError):
        return False
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return now >= started + _REVIEW_WINDOW


# A story that passed review is live. Its author never resubmits it: changes go
# out as a new story with a new id (the editor's Duplicate gives one), and only
# the platform fixes bugs in a live story.
_LIVE_STORY_LOCKED = (
    "This story is live, so it can't be resubmitted. To publish changes, "
    "duplicate it in the editor and submit the copy as a new story."
)


def _submit_refusal(review_doc: Optional[dict], now: datetime) -> Optional[str]:
    """Why the author can't submit this story now, or None if they can.

    Allowed: a story without a review entry (new, or rejected - a rejection
    deletes the entry) and one still waiting for review inside its 7-day
    window. Any other status - `approved`, i.e. live, or one a later review
    step adds - is locked for the author.
    """
    if not review_doc:
        return None
    if review_doc.get("status") != "submitted":
        return _LIVE_STORY_LOCKED
    if _review_window_closed(review_doc, now):
        return "Review window closed — this story is locked until it has been reviewed"
    return None


async def _store_review_entry(db, address: str, story_id: str, review_doc: dict) -> None:
    """Write the frozen review entry, replacing only one still waiting for
    review - in one transaction with a look at twine_live, so a story that went
    live after the submit check (an approval at the very end of its 7 days)
    never gets a waiting entry again: 409. An approval running at the same
    moment conflicts on the entry, and the loser runs again and sees the other
    side. A leftover `approved` record from before approvals moved the whole
    story to twine_live still hits the unique (address, storyId) index: 409."""

    async def store() -> Optional[str]:
        if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
            return "live"
        await db.twine_review.update_one(
            {"address": address, "storyId": story_id, "status": "submitted"},
            {"$set": review_doc},
            upsert=True,
        )
        return "stored"

    try:
        outcome = await run_in_transaction(store)
    except DuplicateKeyError:
        outcome = "live"
    if outcome != "stored":
        raise HTTPException(status_code=409, detail=_LIVE_STORY_LOCKED)


async def _story_store_problems(db, owner: str, story_id: str, passages: list, image_stage: str) -> list:
    """What keeps a checked story's text from being stored as `owner`'s
    submission: a second free story, or an image that isn't in `image_stage`
    (the author's uploads on submit; the frozen review copy for a reviewer's
    edit, which can't add images)."""
    errors: list = []
    # One free story per author; a practice story ($meta_quest true) isn't one.
    access = _extract_storyinit_metadata(passages, ["meta_access"]).get("meta_access")
    if access == "free" and not _is_quest(passages):
        other = await _other_free_story(db, owner, story_id)
        if other:
            title = (other.get("metadata") or {}).get("meta_title") or other.get("name") or other["storyId"]
            errors.append(
                f"You already have a free story ('{title}') — each author may submit "
                "one free story. Set $meta_access to 'trial' or 'paid'."
            )
    errors.extend(_missing_image_problems(owner, story_id, passages, image_stage))
    return errors


def _missing_image_problems(owner: str, story_id: str, passages: list, image_stage: str) -> list:
    """Every [img[...]] must point at an image that is really there in `image_stage`."""
    image_refs = _collect_image_refs(passages)
    if not image_refs:
        return []
    try:
        available = {img["filename"] for img in twine_images.list_images(owner, image_stage, story_id)}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not list story images: {exc}")
    return [
        f"Image '{ref}' is referenced in the story but has not been uploaded"
        for ref in sorted(image_refs)
        if ref not in available
    ]


def _snapshot_fields(doc: dict, passages: list) -> dict:
    """The fields of a review entry worked out from the story's text. Displayed
    metadata is public (shown on the review queue); private metadata holds PII
    for the gated reviewer UI only and is never returned publicly. `tags` are
    the story's genres ($meta_genres). Read from the story as it is played:
    widgets and includes pasted in, so the scene count leaves them out and the
    Legend points count their changes where they are used."""
    played = _played_story(passages, doc.get("storyData") or {})
    rules = story_rules.check_story(played.passages, doc.get("storyData") or {}, played.sources)
    return {
        "metadata": _extract_storyinit_metadata(passages, _METADATA_FIELDS),
        "privateMeta": _extract_storyinit_metadata(passages, _PRIVATE_META_FIELDS),
        # A practice story: marked in the Library, never live, swept after its 7 days.
        "quest": _is_quest(passages),
        # Non-PII, public queue stats.
        "sceneCount": _count_playable_scenes(played.passages),
        "tags": rules.genres or [],
        "coverImage": _story_cover(passages),
        # Most the story can move each Legend pair per character (the sum of
        # its written changes, at most 10): set aside at a character's first run.
        "legendPoints": rules.legend_points,
    }


class TutorialStepRequest(BaseModel):
    """The tutorial step the page is showing (tutorials.json ids)."""
    tutorial: str = Field(min_length=1, max_length=100)
    step: str = Field(min_length=1, max_length=100)


class TutorialFinishRequest(BaseModel):
    """A Finish button: the story the editor has open, if the step reads one."""
    storyId: Optional[str] = Field(default=None, max_length=200)


async def _tutorial_attempt(address: str, tutorial_id: str, step_id: str, story_id: Optional[str]) -> dict:
    try:
        return await tutorials.attempt(address, tutorial_id, step_id, story_id)
    except tutorials.UnknownTutorial as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@player_router.get("/me/tutorials")
async def get_my_tutorials(address: str = Depends(get_current_address)):
    """The player's tutorial progress (backend/tutorials.py)."""
    return await tutorials.progress(address)


class TutorialClaimRequest(BaseModel):
    """The hero whose star map is open."""
    characterId: str = Field(min_length=1, max_length=100)


@player_router.post("/me/tutorials/claim")
async def claim_tutorial_stars(payload: TutorialClaimRequest, address: str = Depends(get_current_address)):
    """A hero's star map: every waiting quest star goes to this hero at once
    (tutorials.claim_open_stars)."""
    try:
        return await tutorials.claim_open_stars(address, payload.characterId)
    except tutorials.HeroCannotClaim as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@player_router.post("/me/tutorials/{tutorial_id}/reset")
async def reset_tutorial(tutorial_id: str, address: str = Depends(get_current_address)):
    """Start an unfinished tutorial over (tutorials.reset): its steps, remembered
    story and ids are forgotten. Answers with the progress."""
    try:
        return await tutorials.reset(address, tutorial_id)
    except tutorials.UnknownTutorial as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except tutorials.TutorialFinished as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@player_router.post("/me/tutorials/{tutorial_id}/steps/{step_id}")
async def finish_tutorial_step(
    tutorial_id: str, step_id: str,
    payload: Optional[TutorialFinishRequest] = None,
    address: str = Depends(get_current_address),
):
    """A tutorial page's Finish button: check the step, earn it if it is the
    player's next one (tutorials.attempt)."""
    return await _tutorial_attempt(address, tutorial_id, step_id, payload.storyId if payload else None)


@player_router.post("/me/twine-stories/{story_id}/check")
async def check_twine_story(
    story_id: str,
    payload: Optional[TutorialStepRequest] = None,
    address: str = Depends(get_current_address),
):
    """The tutorial's "Tutorial check".

    With the step the tutorial page shows (`{tutorial, step}`): that step's own
    check on this story (tutorials.attempt - it earns the step when it is the
    player's next one), answered in the same shape plus `tutorial`, the
    attempt's answer. Early steps read only what they teach, not StoryInit.

    Without: the submit check on the saved working copy, and nothing else - no
    review entry, no image copy, no wallet needed, and a story already in
    review or live may be checked too. `ok` means the story's text would pass
    a submit (warnings may still make it wait). The account's own rules (one
    free story per author, the review window) belong to a real submit and are
    not checked here."""
    if payload is not None:
        attempt = await _tutorial_attempt(address, payload.tutorial, payload.step, story_id)
        return {
            "ok": attempt["passed"],
            "storyId": story_id,
            "status": "passed" if attempt["passed"] else "rejected",
            "errors": attempt["problems"],
            "warnings": [],
            "tutorial": attempt,
        }
    db = get_database()
    doc = await db.twine_stories.find_one(
        {"address": address, "storyId": story_id},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found — save to cloud first")

    result = _check_twine_syntax(doc)
    errors = result["errors"]
    if not errors:
        errors.extend(_missing_image_problems(
            address, story_id, _without_test_characters(doc.get("passages", [])),
            twine_images.STAGE_CREATE,
        ))
    return {
        "ok": not errors,
        "storyId": story_id,
        "status": "rejected" if errors else "passed",
        "errors": errors,
        "warnings": _warning_lines(result),
        "held": result["held"],
        "hasCode": result["hasCode"],
    }


@player_router.post("/me/twine-stories/{story_id}/submit")
async def submit_twine_story_for_review(
    story_id: str, address: str = Depends(get_current_address)
):
    """Run syntax checks on a Twine story and store a snapshot in twine_review."""
    if await key_accounts.has_no_wallet(address):
        raise HTTPException(status_code=403, detail=key_accounts.WALLET_NEEDED_SUBMIT)
    db = get_database()
    doc = await db.twine_stories.find_one(
        {"address": address, "storyId": story_id},
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Story not found — save to cloud first")

    # Checked before anything else - in particular before the image copy below,
    # which would otherwise overwrite the frozen review images.
    existing_review = await db.twine_review.find_one(
        {"address": address, "storyId": story_id},
        {"status": 1, "lastUpdate": 1, "submittedAt": 1},
    )
    refusal = _submit_refusal(existing_review, datetime.now(timezone.utc))
    # A live story id is taken for good, whatever became of its review entry.
    if not refusal and await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
        refusal = _LIVE_STORY_LOCKED
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    result = _check_twine_syntax(doc)
    errors = result["errors"]

    # Text verification first. If the story text itself is invalid, reject now —
    # before touching images.
    if errors:
        return {
            "ok": False,
            "storyId": story_id,
            "status": "rejected",
            "errors": errors,
            "warnings": _warning_lines(result),
        }

    # Everything from here on works on the story without its editor-only test
    # party: TestCharacters is never stored, so it never reaches a played story.
    story_passages = _without_test_characters(doc.get("passages", []))

    errors.extend(await _story_store_problems(
        db, address, story_id, story_passages, twine_images.STAGE_CREATE
    ))

    if errors:
        return {
            "ok": False,
            "storyId": story_id,
            "status": "rejected",
            "errors": errors,
            "warnings": _warning_lines(result),
        }

    now = datetime.now(timezone.utc).isoformat()

    # Stamp the submitter's wallet into the story metadata (overwriting any
    # existing value), so the review and serving pipelines know the owner and can
    # resolve images under twine-images/{wallet}/.../{storyId}.
    await db.twine_stories.update_one(
        {"address": address, "storyId": story_id},
        {"$set": {"storyData.wallet": address}},
    )
    # The submission keeps only the storyData fields the platform knows.
    story_data = _stored_story_data(doc.get("storyData") or {}, address)

    # Freeze a copy of the author's images into the review stage. Done before
    # writing the review doc so a storage failure doesn't leave a review without
    # its images.
    try:
        twine_images.copy_stage(
            address, story_id, twine_images.STAGE_CREATE, twine_images.STAGE_REVIEW
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Could not copy images for review: {exc}"
        )

    # Copy the text: build and store the frozen review snapshot.
    passages_list = story_passages

    review_doc = {
        "address": address,
        "storyId": story_id,
        "name": doc.get("name", ""),
        "ifid": doc.get("ifid", ""),
        # lastUpdate is set to now on every submission, so it marks the last
        # change to the review entry and anchors the 7-day review countdown -
        # resubmitting restarts the timer.
        "lastUpdate": now,
        "storyData": story_data,
        "passages": passages_list,
        "sizeBytes": doc.get("sizeBytes", 0),
        "submittedAt": now,
        "status": "submitted",
        **_warning_fields(result),
        # The test party, checked above: a field of its own, never a scene.
        "testCharacters": result.get("testCharacters"),
        **_snapshot_fields(doc, passages_list),
    }

    await _store_review_entry(db, address, story_id, review_doc)

    return {
        "ok": True,
        "storyId": story_id,
        "status": "submitted",
        "warnings": _warning_lines(result),
        "held": result["held"],
        "hasCode": result["hasCode"],
    }


def _warning_fields(result: dict) -> dict:
    """What a review entry keeps of the check's warnings: each one
    ({place, line, kind, message}), whether the story waits and whether it
    has code. Shown to the author and reviewers only - the public queue gets
    the count and the two flags (list_twine_reviews)."""
    return {"warnings": result["findings"], "held": result["held"], "hasCode": result["hasCode"]}


class PartyCheckRequest(BaseModel):
    testCharacters: str = Field(max_length=story_paste.MAX_SCENE_CHARS)
    storyInit: Optional[str] = Field(default=None, max_length=story_paste.MAX_SCENE_CHARS)


# Problems sent back at most: the editor lists them; a list of thousands of
# empty entries is no use to anyone.
TEST_PARTY_PROBLEMS_MAX = 20


@player_router.post("/twine-test-party")
async def check_test_party(payload: PartyCheckRequest):
    """The editor's Test, Run here and Play of a story with a TestCharacters
    scene (docs/STORY-RULES.md "Test characters"), no login - editing needs
    none. The submit's own party check (test_characters.read_party, the
    StoryInit's $meta_maxCharNum included); nothing is stored. With problems the
    editor doesn't start the story and lists them; else `party` is $char as the
    story reads it (story_party) and `legendPairs` the pairs the editor's Test
    keeps to one side when it carries Legend changes to the next scene."""
    max_chars = _extract_set_value(payload.storyInit or "", "meta_maxCharNum")
    party, problems = test_characters.read_party(payload.testCharacters, max_chars)
    if problems:
        shown = problems[:TEST_PARTY_PROBLEMS_MAX]
        if len(problems) > len(shown):
            shown.append(f"... and {len(problems) - len(shown)} more")
        return {"problems": shown}
    return {
        "problems": [],
        "party": test_characters.story_party(party),
        "legendPairs": [list(pair) for pair in legend.LEGEND_PAIRS],
    }


@player_router.get("/twine-live")
async def list_live_stories():
    """Public shelf of live stories (the Library's "On the shelf"), no login.

    Only what the review queue already shows publicly: the name, the public
    StoryInit metadata (title, author, description, tier, duration, access),
    the genres, the scene count and when it went live - never the story's text
    or privateMeta. Plus the cover's public address (served stage; the
    thumbnail exists only if the editor made one, so both are sent) and
    `plays`, the number of finished or abandoned runs in adventure_log.
    """
    db = get_database()
    cursor = db.twine_live.find(
        {},
        {"_id": 0, "address": 1, "storyId": 1, "name": 1, "metadata": 1, "sceneCount": 1,
         "tags": 1, "coverImage": 1, "approvedAt": 1},
    )
    stories = []
    async for doc in cursor:
        cover = doc.pop("coverImage", None)
        story_id = doc.get("storyId", "")
        doc["cover"] = (
            {
                "thumb": twine_images.public_url("", twine_images.STAGE_SERVED, story_id, cover, thumb=True),
                "full": twine_images.public_url("", twine_images.STAGE_SERVED, story_id, cover),
            }
            if cover
            else None
        )
        doc["plays"] = await db.adventure_log.count_documents({"storyId": story_id})
        stories.append(doc)
    return stories


async def _sweep_quest_submissions(db) -> int:
    """Delete practice stories ($meta_quest true) whose 7 days of grace are over,
    with their review-stage images: they never reach the reviewers, so a quest
    can always finish. Lazily, when the review list is read (no background job
    on Cloud Run), like expired market offers. Each delete is conditional on
    the entry as read, so a resubmit in between survives. Returns how many."""
    now = datetime.now(timezone.utc)
    swept = 0
    cursor = db.twine_review.find(
        {"status": "submitted", "quest": True},
        {"address": 1, "storyId": 1, "status": 1, "lastUpdate": 1, "submittedAt": 1},
    )
    async for entry in cursor:
        if not _review_window_closed(entry, now):
            continue
        unchanged = {
            field: entry[field] if field in entry else {"$exists": False}
            for field in ("lastUpdate", "submittedAt")
        }
        result = await db.twine_review.delete_one(
            {"address": entry["address"], "storyId": entry["storyId"], "status": "submitted", "quest": True,
             **unchanged}
        )
        if result.deleted_count:
            swept += 1
            try:
                twine_images.delete_stage(entry["address"], twine_images.STAGE_REVIEW, entry["storyId"])
            except Exception:
                pass  # best effort, as on Delete; scripts/cleanup_story_images.py finds leftovers
    return swept


@player_router.get("/twine-reviews")
async def list_twine_reviews():
    """Public list of all stories submitted for review, from every author.

    `lastUpdate` is refreshed on every submission, so it anchors the 7-day review
    window - resubmitting a story restarts the countdown. This is a read-only
    preview; opening/reviewing a submission happens via a separate gated UI.
    Practice stories past their 7 days are swept first (_sweep_quest_submissions);
    `quest` marks the others.
    """
    db = get_database()
    await _sweep_quest_submissions(db)
    # Only stories waiting for review; an approved entry is just a record (the
    # story itself is in twine_live).
    cursor = db.twine_review.find(
        {"status": "submitted"},
        {
            "_id": 0,
            "address": 1,
            "storyId": 1,
            "name": 1,
            "lastUpdate": 1,
            "submittedAt": 1,
            "status": 1,
            # Public, author-provided metadata only. privateMeta (PII) is never
            # projected here.
            "metadata": 1,
            "sceneCount": 1,
            "tags": 1,
            "coverImage": 1,
            # Only counted below: a warning names scenes and code, which would
            # give the story away.
            "warnings": 1,
            "held": 1,
            "hasCode": 1,
            "quest": 1,
            # Needed only to derive sceneCount/tags for older submissions that
            # predate those fields; stripped from the response below.
            "passages": 1,
            "storyData": 1,
        },
    )
    results = []
    async for doc in cursor:
        passages = doc.pop("passages", [])
        story_data = doc.pop("storyData", {})
        if "held" not in doc:
            # Submitted before warnings had weights: worked out once here.
            check = _check_twine_syntax({"name": doc.get("name"), "passages": passages, "storyData": story_data})
            doc.update({"warnings": check["findings"], "held": check["held"], "hasCode": check["hasCode"]})
        doc["warningCount"] = len(doc.pop("warnings", None) or [])
        doc["held"] = bool(doc.get("held"))
        doc["hasCode"] = bool(doc.get("hasCode"))
        # A practice story: the Library marks it (older entries read it from the text).
        doc["quest"] = bool(doc["quest"]) if "quest" in doc else _is_quest(passages)
        # Back-fill on read for entries submitted before scenes/tags existed, so
        # every preview shows its stats and tag symbols without a resubmit.
        if doc.get("sceneCount") is None:
            doc["sceneCount"] = _count_playable_scenes(passages)
        if not doc.get("tags"):
            doc["tags"] = story_rules.check_story(passages, story_data).genres or []
        cover = doc.pop("coverImage", None) or _story_cover(passages)
        if cover:
            doc["imageUrl"] = twine_images.public_url(
                doc["address"], twine_images.STAGE_REVIEW, doc["storyId"], cover
            )
            doc["imageThumbUrl"] = twine_images.public_url(
                doc["address"], twine_images.STAGE_REVIEW, doc["storyId"], cover, thumb=True
            )
        results.append(doc)
    results.sort(key=lambda d: d.get("lastUpdate", ""), reverse=True)
    return results


@player_router.delete("/twine-reviews/{owner}/{story_id}")
async def delete_twine_review(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """Remove a waiting submission from the review queue (the Delete button on
    the review page): its author during the 7 days of grace, an admin at any
    time. Reviewers reject instead (reject_twine_review, which records why).

    Deletes the frozen twine_review doc and purges its review-stage images. The
    author's story in the editor (twine_stories) and their working create-stage
    images are left untouched - this only clears the submitted copy, and the
    author may submit again.
    """
    admin = await roles.is_admin(address)
    if not admin and address != owner:
        raise HTTPException(status_code=403, detail="Only the author or an admin may delete a submission")

    db = get_database()
    entry = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id, "status": "submitted"},
        {"lastUpdate": 1, "submittedAt": 1, "status": 1},
    )
    if entry is None:
        raise HTTPException(status_code=404, detail="Review submission not found")
    if not admin and _review_window_closed(entry, datetime.now(timezone.utc)):
        raise HTTPException(
            status_code=409,
            detail="The 7 days of grace are over: the story waits for the reviewers, and only an admin may delete it now",
        )
    # Conditional on what was read: a resubmit in between (new lastUpdate)
    # leaves the new version alone - the author decides again on it.
    unchanged = {
        field: entry[field] if field in entry else {"$exists": False}
        for field in ("lastUpdate", "submittedAt")
    }
    result = await db.twine_review.delete_one(
        {"address": owner, "storyId": story_id, "status": "submitted", **unchanged}
    )
    if result.deleted_count == 0:
        raise HTTPException(status_code=409, detail="The submission just changed - please try again")

    # Purge the frozen review-stage images (best-effort; the DB removal, which
    # takes the entry out of the queue, has already succeeded). The owner's
    # create-stage working images are never touched.
    try:
        twine_images.delete_stage(owner, twine_images.STAGE_REVIEW, story_id)
    except Exception:
        pass

    return {"ok": True, "owner": owner, "storyId": story_id}


class RejectReviewRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000, description="Why the story was rejected")


@player_router.post("/twine-reviews/{owner}/{story_id}/reject")
async def reject_twine_review(
    owner: str,
    story_id: str,
    payload: RejectReviewRequest,
    address: str = Depends(get_current_address),
):
    """Reject a submission (reviewer or admin only).

    Records a minimal line in twine_rejected (title, author name and wallet,
    tier, scene count, reason) for the public rejected list, then removes the submission
    from the queue exactly like delete_twine_review - which also unlocks the
    author to fix the story and submit it again. One doc per rejection, so a
    story rejected twice shows up twice. Like approval, only after the story's
    7 days (delete_twine_review: the author during the 7 days, an admin at any time).
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")

    reason = payload.reason.strip()
    if not reason:
        raise HTTPException(status_code=400, detail="A reason is required")

    db = get_database()

    waiting = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id}, {"status": 1, "lastUpdate": 1, "submittedAt": 1}
    )
    if not waiting:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(waiting, datetime.now(timezone.utc))
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    async def reject() -> Optional[bool]:
        # One transaction: the submission leaves the queue and its rejection
        # is recorded together - two reviewers rejecting at once record it
        # once (the second finds nothing left to reject).
        review = await db.twine_review.find_one(
            {"address": owner, "storyId": story_id},
            {"name": 1, "metadata": 1, "sceneCount": 1, "passages": 1,
             "status": 1, "lastUpdate": 1, "submittedAt": 1},
        )
        if not review:
            return None
        if _review_refusal(review, datetime.now(timezone.utc)):
            return False  # changed since the check above
        if (await db.twine_review.delete_one({"address": owner, "storyId": story_id})).deleted_count != 1:
            return None

        metadata = review.get("metadata") or {}
        scene_count = review.get("sceneCount")
        if scene_count is None:
            scene_count = _count_playable_scenes(review.get("passages", []))

        await db.twine_rejected.insert_one({
            "address": owner,
            "storyId": story_id,
            "title": metadata.get("meta_title") or review.get("name") or "Untitled",
            "author": metadata.get("meta_author"),
            "tier": metadata.get("meta_adventureTier"),
            "sceneCount": scene_count,
            "reason": reason,
            "rejectedAt": datetime.now(timezone.utc).isoformat(),
            "rejectedBy": address,
        })
        return True

    outcome = await run_in_transaction(reject)
    if outcome is None:
        raise HTTPException(status_code=404, detail="Review submission not found")
    if outcome is False:
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please try again")

    # Remove the submission's frozen review-stage images (images +
    # thumbnails under twine-images/{owner}/review/{storyId}/). The author's own
    # create-stage images and working copy stay, so they can fix and resubmit.
    try:
        twine_images.delete_stage(owner, twine_images.STAGE_REVIEW, story_id)
    except Exception as exc:
        # Best-effort: the story is already out of the queue. Logged so leftover
        # files in storage can be found and cleaned up.
        print(f"[reject] review images not deleted for {owner}/{story_id}: {type(exc).__name__}: {exc}")

    return {"ok": True, "owner": owner, "storyId": story_id}


@player_router.get("/me/roles")
async def get_my_roles(address: str = Depends(get_current_address)):
    """The staff roles of the signed-in wallet, so pages can show reviewer
    tools. Every reviewer route checks the role again itself."""
    granted = await roles.get_roles(address)
    return {
        "reviewer": roles.ROLE_REVIEWER in granted or roles.ROLE_ADMIN in granted,
        "admin": roles.ROLE_ADMIN in granted,
        # The page shows a submission's author their own Delete button.
        "address": address,
    }


@player_router.get("/twine-reviews/{owner}/{story_id}/story")
async def get_twine_review_story(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """A submission's frozen copy, for a reviewer to open in the story editor
    and test-play it (reviewer or admin only). The editor keeps it as a local
    review copy (twinejs-integrated src/util/review-copies.ts): never synced to
    the reviewer's cloud, never submitted, images from the owner's review
    stage. privateMeta isn't sent. testCharacters is the submission's test
    party, which the editor puts back as a TestCharacters scene."""
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    review = await db.twine_review.find_one(
        {"address": owner, "storyId": story_id},
        {"_id": 0, "storyId": 1, "name": 1, "ifid": 1, "storyData": 1,
         "passages": 1, "testCharacters": 1, "lastUpdate": 1, "status": 1},
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    # Stored as it was submitted, so possibly before a rule existed: the editor
    # shows the problems and keeps Test and Play off for the copy until a Save
    # review passes (twinejs-integrated src/util/review-copies.ts). The
    # warnings never stop that; they are what the reviewer reads.
    check = _submission_check(review)
    return {
        "owner": owner, **review,
        "checkProblems": check["errors"],
        "checkWarnings": check["findings"],
        "held": check["held"],
        "hasCode": check["hasCode"],
    }


def _submission_check(review: dict) -> dict:
    """Today's story check on a stored submission: its name, scenes and story
    data. A submission made before a rule existed can fail it."""
    return _check_twine_syntax({
        "name": review.get("name"),
        "passages": review.get("passages") or [],
        "storyData": review.get("storyData") or {},
    })


def _submission_problems(review: dict) -> List[str]:
    """The refusals of today's story check on a stored submission."""
    return _submission_check(review)["errors"]


_LIVE_ID_TAKEN = "Another live story already uses this story id"


def _review_refusal(review_doc: dict, now: datetime) -> Optional[str]:
    """Why a submission can't be reviewed (approved or rejected) now, or None
    if it can: only a story still waiting whose 7-day window has closed, so
    its author can no longer update it. It then waits with no time limit."""
    if review_doc.get("status") != "submitted":
        return "This story has already been reviewed"
    if not _review_window_closed(review_doc, now):
        return "The author can still update this story - review it once its 7 days have passed"
    return None


def _live_story_doc(review: dict, reviewer: str, now: str) -> dict:
    """The live copy of an approved submission. `_id` is the story id, so only
    one story per id can be live: its images sit under served/{storyId}/,
    which isn't per author. The review entry is deleted on approval, so
    privateMeta (reviewer message, email, real name, fallback wallet) moves
    here too - never sent to anyone, and never copied into a snapshot.

    `passages` is the story as players play it, with widgets and includes
    pasted in - what the check read on approval; `sourcePassages` the
    writer's own version, kept only when the two differ (platform fixes and
    Load live version start from it)."""
    played = _played_story(review.get("passages", []), review.get("storyData", {}))
    return {
        "_id": review["storyId"],
        "address": review["address"],
        "storyId": review["storyId"],
        "name": review.get("name", ""),
        "ifid": review.get("ifid", ""),
        "storyData": review.get("storyData", {}),
        "passages": played.passages,
        "sourcePassages": review.get("passages", []) if played.changed else None,
        "metadata": review.get("metadata", {}),
        "sceneCount": review.get("sceneCount"),
        "tags": review.get("tags", []),
        "coverImage": review.get("coverImage"),
        # Worked out from the text that goes live (older entries lack it).
        "legendPoints": story_rules.check_story(
            played.passages, review.get("storyData", {}), played.sources
        ).legend_points,
        "testCharacters": review.get("testCharacters"),
        "privateMeta": review.get("privateMeta") or {},
        # Who changed the submission in review (Save review), kept with it.
        "reviewEdits": review.get("reviewEdits", []),
        "submittedAt": review.get("submittedAt"),
        "approvedAt": now,
        "approvedBy": reviewer,
    }


@player_router.put("/twine-reviews/{owner}/{story_id}")
async def save_twine_review(
    owner: str,
    story_id: str,
    payload: TwineStoryPayload,
    address: str = Depends(get_current_address),
):
    """Save a reviewer's edits to a submission (reviewer or admin only).

    The reviewer edits the submission in the editor as a review copy and saves
    it here (the editor's "Save review"); Approve then publishes this version.
    Only while the story waits for review, like approving: after its 7 days, so
    its author can't overwrite the edit. The edit passes the same checks as a
    submit, and its images must be in the frozen review stage (a review copy
    can't add any). The submission stays the author's - its id, name, IFID and
    owner wallet are kept, and lastUpdate isn't touched, so the 7 days don't
    start again. Each save is recorded in reviewEdits (who, when).

    The story's code never makes this request: the editor runs stories in a
    sealed frame without the reviewer's login (twinejs-integrated
    src/util/replace-dom.ts).
    """
    import json

    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    key = {"address": owner, "storyId": story_id}
    review = await db.twine_review.find_one(
        key, {"status": 1, "lastUpdate": 1, "submittedAt": 1, "name": 1, "ifid": 1}
    )
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(review, datetime.now(timezone.utc))
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)

    # The reviewer's copy has local ids of its own; the submission keeps the author's.
    doc = payload.model_dump()
    story_data = _stored_story_data(doc.get("storyData") or {}, owner)
    doc.update({
        "address": owner, "storyId": story_id, "storyData": story_data,
        "name": review.get("name", ""), "ifid": review.get("ifid", ""),
    })

    result = _check_twine_syntax(doc)
    errors = result["errors"]
    passages = _without_test_characters(doc.get("passages", []))
    if not errors:
        errors.extend(await _story_store_problems(db, owner, story_id, passages, twine_images.STAGE_REVIEW))
    if errors:
        return {"ok": False, "owner": owner, "storyId": story_id, "status": "rejected",
                "errors": errors, "warnings": _warning_lines(result)}

    now = datetime.now(timezone.utc).isoformat()
    stored = {**doc, "passages": passages}
    edit = {
        "storyData": story_data,
        "passages": passages,
        "sizeBytes": len(json.dumps(stored, default=str).encode()),
        **_warning_fields(result),
        # The saved copy is the whole submission, its test party included.
        "testCharacters": result.get("testCharacters"),
        **_snapshot_fields(doc, passages),
        "editedAt": now,
        "editedBy": address,
    }
    # Only the entry as read: still waiting, not resubmitted or approved meanwhile.
    current = {**key, "status": "submitted"}
    if review.get("lastUpdate"):
        current["lastUpdate"] = review["lastUpdate"]
    saved = await db.twine_review.update_one(
        current, {"$set": edit, "$push": {"reviewEdits": {"by": address, "at": now}}}
    )
    if saved.modified_count != 1:
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please reload it")
    return {"ok": True, "owner": owner, "storyId": story_id, "status": "submitted",
            "warnings": _warning_lines(result), "held": result["held"], "hasCode": result["hasCode"]}


@player_router.post("/twine-reviews/{owner}/{story_id}/approve")
async def approve_twine_review(
    owner: str, story_id: str, address: str = Depends(get_current_address)
):
    """Approve a submission (reviewer or admin only): the story goes live.

    Only after its 7-day window. The review-stage images are copied to the
    served stage first; then one transaction stores the live copy in
    twine_live (what adventures play, with who approved it and when) and
    deletes the review entry: twine_review holds only stories waiting for
    review, and twine_live keeps the story locked for its author. The
    review-stage images are removed last.
    """
    if not await roles.is_reviewer(address):
        raise HTTPException(status_code=403, detail="Reviewer or admin only")
    db = get_database()
    key = {"address": owner, "storyId": story_id}

    review = await db.twine_review.find_one(key, {"status": 1, "lastUpdate": 1, "submittedAt": 1})
    if not review:
        raise HTTPException(status_code=404, detail="Review submission not found")
    refusal = _review_refusal(review, datetime.now(timezone.utc))
    if refusal:
        raise HTTPException(status_code=409, detail=refusal)
    if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
        raise HTTPException(status_code=409, detail=_LIVE_ID_TAKEN)
    # What goes live passes today's story check, also a submission made before
    # it existed: the reviewer fixes it in the editor and uses Save review.
    stored = await db.twine_review.find_one(key, {"name": 1, "passages": 1, "storyData": 1})
    # A practice story never goes live - also one whose author forgot the mark in a real story.
    if _is_quest((stored or {}).get("passages") or []):
        raise HTTPException(
            status_code=409,
            detail=f"This is a practice story (${_QUEST_VAR} true in StoryInit): it never goes live. "
            f"If it is meant as a real story, its author sets ${_QUEST_VAR} to false and submits it again.",
        )
    check = _submission_check(stored or {})
    problems = check["errors"]
    if problems:
        more = f" (and {len(problems) - 1} more)" if len(problems) > 1 else ""
        raise HTTPException(
            status_code=409,
            detail=f"This submission fails the story check: {problems[0]}{more}. "
            "Open it in the editor, fix it and use Save review - or reject it if only "
            "its author can fix it (the story's name).",
        )
    # A story with JavaScript, or something the platform can't play yet, waits
    # until there are rules: the check can't follow what it does once live.
    if check["held"]:
        first = next(w for w in check["findings"] if w["kind"] in story_rules.HOLDING_KINDS)
        raise HTTPException(
            status_code=409,
            detail="This story waits until there are rules for what it uses - JavaScript or "
            f"something the platform can't play yet: {story_rules.finding_text(first)}. "
            "Leave it waiting, or fix it in the editor and use Save review.",
        )

    try:
        twine_images.copy_stage(owner, story_id, twine_images.STAGE_REVIEW, twine_images.STAGE_SERVED)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy images for the live story: {exc}")

    async def approve() -> Optional[str]:
        # Read again inside the transaction, so everything decided here is current.
        current = await db.twine_review.find_one(key)
        if not current:
            return "missing"
        if _review_refusal(current, datetime.now(timezone.utc)):
            return "changed"
        if await db.twine_live.find_one({"_id": story_id}, {"_id": 1}):
            return "taken"
        now = datetime.now(timezone.utc).isoformat()
        await db.twine_live.insert_one(_live_story_doc(current, address, now))
        # The whole story moves: twine_review holds only stories waiting for
        # review. Who approved it and when is on the live copy; twine_live
        # also keeps its author from submitting that story id again.
        moved = await db.twine_review.delete_one({**key, "status": "submitted"})
        if moved.deleted_count != 1:
            return None  # changed meanwhile: rolls the live copy back
        return "approved"

    try:
        outcome = await run_in_transaction(approve)
    except DuplicateKeyError:
        outcome = "taken"

    if outcome != "approved":
        if outcome != "taken":
            # Nothing went live: drop the served copy again (best effort).
            try:
                twine_images.delete_stage(owner, twine_images.STAGE_SERVED, story_id)
            except Exception as exc:
                print(f"[approve] served images not removed for {owner}/{story_id}: {type(exc).__name__}: {exc}")
        if outcome == "missing":
            raise HTTPException(status_code=404, detail="Review submission not found")
        if outcome == "taken":
            raise HTTPException(status_code=409, detail=_LIVE_ID_TAKEN)
        raise HTTPException(status_code=409, detail="The submission changed meanwhile - please try again")

    try:
        twine_images.delete_stage(owner, twine_images.STAGE_REVIEW, story_id)
    except Exception as exc:
        # Best effort: the story is live with its served images.
        print(f"[approve] review images not deleted for {owner}/{story_id}: {type(exc).__name__}: {exc}")

    return {"ok": True, "owner": owner, "storyId": story_id, "status": "approved"}


@player_router.get("/twine-rejected")
async def list_twine_rejected():
    """Public list of rejected stories, newest first - minimal fields only."""
    db = get_database()
    cursor = db.twine_rejected.find(
        {},
        {
            "_id": 0,
            "address": 1,
            "storyId": 1,
            "title": 1,
            "author": 1,
            "tier": 1,
            "sceneCount": 1,
            "reason": 1,
            "rejectedAt": 1,
        },
    ).sort("rejectedAt", -1).limit(500)
    return [doc async for doc in cursor]


# ── Twine story images ──────────────────────────────────────────────────

from backend import twine_images, roles

# Reject absurdly large uploads outright (full image). Thumbnails are tiny.
_MAX_IMAGE_BYTES = 10 * 1024 * 1024


async def _authorize_story_owner(story_id: str, address: str) -> str:
    """Authorize image management and return the story OWNER's wallet.

    Images live under the owner's wallet path, so an admin reviewing another
    user's story still reads/writes the owner's folder, not their own. The
    caller must be the owner or an admin. A story not yet synced to the cloud
    has no recorded owner, so the caller is treated as the owner (local-first).
    """
    db = get_database()
    existing = await db.twine_stories.find_one(
        {"storyId": story_id}, {"_id": 0, "address": 1}
    )
    owner = existing.get("address") if existing else address

    if owner != address and not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Not authorized for this story")

    return owner


@player_router.post("/me/twine-stories/{story_id}/images/copy-from/{source_id}")
async def copy_twine_story_images(
    story_id: str, source_id: str, address: str = Depends(get_current_address)
):
    """Copy a story's working images to another story: the editor's Duplicate
    gives the copy a new id, whose image folder starts empty. Both stories must
    be the caller's (or the caller an admin); a story not synced yet counts as
    the caller's, like an upload."""
    if story_id == source_id:
        raise HTTPException(status_code=400, detail="A story can't copy its own images")
    owner = await _authorize_story_owner(story_id, address)
    source_owner = await _authorize_story_owner(source_id, address)
    try:
        copied = twine_images.copy_story(source_owner, source_id, owner, story_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Could not copy the images: {exc}")
    return {"ok": True, "storyId": story_id, "copied": copied}


@player_router.get("/me/twine-stories/{story_id}/images")
async def list_twine_story_images(
    story_id: str, address: str = Depends(get_current_address)
):
    """List a story's uploaded (create-stage) images (metadata + public URLs)."""
    owner = await _authorize_story_owner(story_id, address)
    return twine_images.list_images(owner, twine_images.STAGE_CREATE, story_id)


@player_router.post("/me/twine-stories/{story_id}/images")
async def upload_twine_story_image(
    story_id: str,
    file: UploadFile = File(...),
    thumb: Optional[UploadFile] = File(None),
    filename: Optional[str] = Form(None),
    address: str = Depends(get_current_address),
):
    """Upload a full image (and optional client-generated thumbnail) for a story.

    The stored filename is sanitised and returned; that is the token the author
    references in passage text as `[img[<filename>]]`.
    """
    owner = await _authorize_story_owner(story_id, address)

    if not twine_images.is_allowed_content_type(file.content_type or ""):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported image type: {file.content_type}",
        )

    data = await file.read()
    if len(data) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image too large (max 10 MB)")
    if not data:
        raise HTTPException(status_code=400, detail="Empty image")

    # Keep the author-facing name, but force its extension to match the content.
    requested = filename or file.filename or "image"
    ext = twine_images.extension_for_content_type(file.content_type or "") or ""
    stem = twine_images.sanitize_filename(requested)
    stem_no_ext, _ = os.path.splitext(stem)
    final_name = f"{stem_no_ext}{ext}" if ext else stem

    stage = twine_images.STAGE_CREATE
    twine_images.upload_image(
        owner,
        stage,
        story_id,
        final_name,
        data,
        file.content_type or "application/octet-stream",
    )

    if thumb is not None:
        thumb_data = await thumb.read()
        if thumb_data:
            twine_images.upload_image(
                owner,
                stage,
                story_id,
                final_name,
                thumb_data,
                thumb.content_type or file.content_type or "image/jpeg",
                thumb=True,
            )

    return {
        "ok": True,
        "filename": final_name,
        "url": twine_images.public_url(owner, stage, story_id, final_name),
        "thumbUrl": twine_images.public_url(
            owner, stage, story_id, final_name, thumb=True
        ),
    }


@player_router.delete("/me/twine-stories/{story_id}/images/{filename}")
async def delete_twine_story_image(
    story_id: str, filename: str, address: str = Depends(get_current_address)
):
    """Delete a story's (create-stage) image (full + thumbnail)."""
    owner = await _authorize_story_owner(story_id, address)

    safe = twine_images.sanitize_filename(filename)
    existed = twine_images.delete_image(
        owner, twine_images.STAGE_CREATE, story_id, safe
    )
    if not existed:
        raise HTTPException(status_code=404, detail="Image not found")
    return {"ok": True, "filename": safe}


# ── Adventures: a party playing a story ─────────────────────────────────────
#
# See backend/adventures.py for the session lifecycle. These routes are thin:
# the DB is the only source of truth, so a reload that lands on another
# container resumes through GET /me/adventures/{id}.


class StartAdventureRequest(BaseModel):
    """Send a party of the caller's characters into a story."""

    storyAuthor: str = Field(..., description="Wallet address of the story's author")
    storyId: str = Field(..., description="The story to play")
    characterIds: List[str] = Field(..., description="The party, in marching order (front first)")
    leadId: Optional[str] = Field(None, description="The party lead; defaults to the first character")


class AdventureStepRequest(BaseModel):
    """One move from scene to scene, as the client saw it."""

    seq: int = Field(..., description="The step counter the client last received")
    fromPassage: str = Field(..., description="The scene being left")
    toPassage: str = Field(..., description="The scene being entered")
    vars: Dict = Field(
        default_factory=dict,
        description="SugarCube State.variables after entering toPassage (server vars $char/$lead are ignored)",
    )


def _adventure_http_error(exc: adventures.AdventureError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@player_router.post("/me/adventures")
async def start_my_adventure(
    payload: StartAdventureRequest, address: str = Depends(get_current_address)
):
    """Start an adventure. Returns the new session, ready to play from its start passage.

    Admins only until the engine replaces today's step API, which trusts the
    browser (ARCHITECTURE.md "Today's adventure API"): with a live story
    anyone could read every scene through GET .../story, step straight to an
    ending, or get a paid run back by stepping to LastResort. No page calls
    this yet; the gate keeps the API from opening with the first approval."""
    if not await roles.is_admin(address):
        raise HTTPException(status_code=403, detail="Adventures are not open yet")
    try:
        return await adventures.start_adventure(
            address, payload.storyAuthor, payload.storyId, payload.characterIds, payload.leadId
        )
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)


@player_router.get("/me/adventures")
async def list_my_adventures(address: str = Depends(get_current_address)):
    """The caller's running adventures - who is in which story, without variables.

    Also finishes or undoes anything a crashed request left half done.
    """
    return {"adventures": await adventures.list_adventures(address)}


@player_router.get("/me/adventures/{session_id}")
async def get_my_adventure(session_id: str, address: str = Depends(get_current_address)):
    """Full state of one adventure (passage, vars, serverVars, members) to resume it."""
    try:
        return await adventures.get_adventure(address, session_id)
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)


@player_router.get("/me/adventures/{session_id}/story")
async def get_my_adventure_story(session_id: str, address: str = Depends(get_current_address)):
    """The pinned story version (storyData + passages) this adventure plays."""
    try:
        return await adventures.get_adventure_story(address, session_id)
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)


@player_router.post("/me/adventures/{session_id}/step")
async def step_my_adventure(
    session_id: str, payload: AdventureStepRequest, address: str = Depends(get_current_address)
):
    """Record a move to the next scene.

    409 = the client's state is stale (another tab, a lost reply, a finished
    run); the response's `current` is the state to resync to. Reaching an
    ending returns status "done" with the outcome.
    """
    try:
        return await adventures.record_step(
            address, session_id, payload.seq, payload.fromPassage, payload.toPassage, payload.vars
        )
    except adventures.StepConflict as exc:
        raise HTTPException(
            status_code=409, detail={"message": str(exc), "current": exc.view}
        )
    except adventures.AdventureError as exc:
        raise _adventure_http_error(exc)
