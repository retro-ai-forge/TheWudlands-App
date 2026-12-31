"""A character as the routes answer it (pydantic response models), shared by the
character, action, storage and market routes.
"""

from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional


class AdventurePointerResponse(BaseModel):
    """A character's back-pointer to the adventure session it is playing in."""

    sessionId: str = Field(..., description="adventure_sessions id, shared by the whole party")
    storyId: str = Field(..., description="The story being played")
    title: str = Field(..., description="The story's title, for display")
    coverImage: Optional[str] = Field(None, description="The story's cover picture (its file name), None without one")


class CharacterAvailabilityResponse(BaseModel):
    """Availability: on an adventure, and which; resting at a camp on it."""

    inAdventure: bool = Field(
        False,
        description="Player-toggled - whether this character is currently out on an adventure, away from the shared vault. Changes where unequip_item sends a freed item.",
    )
    adventure: Optional[AdventurePointerResponse] = Field(
        None,
        description="The running adventure this character is in, or null. Every party member of the same run carries the same sessionId; the frontend opens the run through it.",
    )
    resting: bool = Field(False, description="Resting at a camp on the adventure: crafting works from the camp then")
    restLocation: Optional[str] = Field(None, description="The camp's kind (cave, forest, prairie, ruin, dungeon)")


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
    """Pan offset (pixels, at 1x zoom) applied to the source portrait image.
    Finite numbers only, like PortraitAreaResponse."""

    x: float = Field(..., allow_inf_nan=False, description="Horizontal pan offset")
    y: float = Field(..., allow_inf_nan=False, description="Vertical pan offset")


class PortraitAreaResponse(BaseModel):
    """
    A crop rectangle expressed as fractions (0-1) of the source portrait
    image's natural width/height, portable across any render size.

    Finite numbers only: Python's JSON reader takes NaN and Infinity in a
    request, and a stored one fails every answer that carries it without a
    response model (500; answers with one write null).
    """

    x: float = Field(..., allow_inf_nan=False, description="Left edge, as a fraction of the image width")
    y: float = Field(..., allow_inf_nan=False, description="Top edge, as a fraction of the image height")
    width: float = Field(..., allow_inf_nan=False, description="Width, as a fraction of the image width")
    height: float = Field(..., allow_inf_nan=False, description="Height, as a fraction of the image height")
    aspectRatio: float = Field(
        ...,
        allow_inf_nan=False,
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
            "'body' | 'backpack' | 'saddlepack' | 'cart' | 'home' | 'camp' | 'pool' (the shared vault) | 'crafting' - "
            "'crafting' means borrowed for a craft in progress (activeCraft.borrowedInstances), back where it came "
            "from when finish_craft releases it"
        ),
    )
    slotRef: List[str] = Field(default_factory=list)
    createdAt: str
    quantity: Optional[int] = None


class CharacterCraftingResponse(BaseModel):
    """Temporary crafting-session staging area - filled by start_craft from
    the active storage (home or camp) and the carried bags, drained by
    finish_craft."""

    itemBalances: Dict[str, int] = Field(default_factory=dict)
    activeCraft: Optional[dict] = Field(
        None,
        description=(
            "In-progress craft, if any - {familyId, tier, count, readyAt, takes, "
            "borrowedInstances: [{instanceId, source, slotRef, wear}], chain, storage}. One job at a time."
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
    backpackSlotsUsed: int = Field(0, description="Backpack slots taken (backend.items_catalog.bag_slots_used)")
    backpackCapacity: int = Field(0, description="The worn backpack's slots, 0 without one (bag_capacity)")
    saddlepackSlotsUsed: int = Field(0, description="Saddlepack slots taken")
    saddlepackCapacity: int = Field(0, description="The worn saddlepack's slots, 0 without one")
    cartSlotsUsed: int = Field(0, description="Cart slots taken")
    cartCapacity: int = Field(0, description="The worn cart's slots, 0 without one")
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
    runes: Dict[str, str] = Field(
        default_factory=dict,
        description="Runes bound to the soul page's places, {place number: item id}, e.g. {'1': 'rune_mind_3'} (backend.runes)",
    )
    attrNow: Optional[CharacterAttributeResponse] = Field(
        None,
        description="Current attribute values: attr (the maximum) minus temporary losses (backend.condition)",
    )
    attrLost: Dict[str, int] = Field(
        default_factory=dict,
        description="Temporary points lost per attribute, e.g. {'endu': 2}; heals 1 point per 20h free",
    )
    tomesRead: Dict[str, str] = Field(
        default_factory=dict,
        description="When the hero last read a tome of each group, {'body': ISO, 'soul': ISO}: one of each a year (backend.tomes)",
    )
    nextHealAt: Optional[str] = Field(
        None,
        description="When the next point heals (ISO), or null - nothing to heal, a drained group, or out foraging/crafting/adventuring",
    )
    stats: Dict[str, int] = Field(
        default_factory=lambda: {"adventureFinished": 0, "adventureRunAway": 0, "adventureStories": 0, "salvaged": 0},
        description="Cumulative counters: adventureFinished (runs stood), adventureRunAway (runs fled), "
        "adventureStories (different stories ended), salvaged (pieces salvaged)",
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
