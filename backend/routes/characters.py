"""A player's characters: reading them, creating and deleting one, the portrait,
the prime profession, the dev adventure and rest toggles, and the soul slots.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Dict, List, Optional
import asyncio
import logging
from pymongo.errors import PyMongoError
from backend.character import AttributeStats, Character, PortraitArea, ProfStats
from backend.db import get_database, run_in_transaction
from backend import character_creation, character_names, foraging, market
from backend.players import (
    _insert_character,
    get_character_home,
    get_character_camp,
    get_player_vault,
    delete_character,
    get_character_previews,
    get_single_character,
    get_player,
    grant_home_starter_kit,
    set_in_adventure,
    set_prime_profession,
    set_resting,
    update_character_portrait,
)
from backend import items_catalog
from backend.resources_catalog import resolve_trapping_options
from backend.craft_catalog import resolve_blueprint_trapping_options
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

from backend.routes.deps import get_current_address
from backend.routes.models import (
    CharacterAttributeResponse,
    PlayerDataResponse,
    PortraitAreaResponse,
    PortraitPan,
)

router = APIRouter(prefix="/api/auth", tags=["characters"])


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


@router.get("/me/characters/previews")
async def get_my_character_previews(address: str = Depends(get_current_address)):
    """Fastest possible grid load — reads only player_characters (one small doc)."""
    previews = await get_character_previews(address)
    return {"address": address, "characters": previews}


@router.get("/me/characters/{character_id}/full")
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


@router.get("/me/characters/{character_id}/home")
async def get_my_character_home(character_id: str, address: str = Depends(get_current_address)):
    """Lazy-load: this character's home items and itemBalances. First returns
    the player's own overdue market offers, so their goods are back home."""
    await market.sweep_expired(address)
    return await get_character_home(address, character_id)


@router.get("/me/characters/{character_id}/camp")
async def get_my_character_camp(character_id: str, address: str = Depends(get_current_address)):
    """Lazy-load: this character's camp items and itemBalances."""
    return await get_character_camp(address, character_id)


@router.get("/me/vault")
async def get_my_vault(address: str = Depends(get_current_address)):
    """Lazy-load: just the player vault (items + itemBalances)."""
    vault = await get_player_vault(address)
    return vault


def _to_portrait_area(model: PortraitAreaResponse) -> PortraitArea:
    """PortraitAreaResponse (camelCase, request or response) -> the PortraitArea
    dataclass (snake_case) - not a blind **model_dump() spread since
    aspectRatio/aspect_ratio don't share a name."""
    return PortraitArea(x=model.x, y=model.y, width=model.width, height=model.height, aspect_ratio=model.aspectRatio)


@router.post("/me/characters", response_model=PlayerDataResponse)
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
        await _insert_character(address, character)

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
    return await _player_after_commit(address, character.id)


async def _player_after_commit(address: str, character_id: str) -> dict:
    """The new character, as the answer to its creation, which has already
    committed.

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
            return (await get_player(address, character_id)).to_dict()
        except PyMongoError:
            if wait is None:
                logging.getLogger(__name__).exception("Reading %s after a committed write failed", address)
                return {"address": address, "characters": []}
            await asyncio.sleep(wait)
    raise AssertionError("unreachable")


@router.delete("/me/characters/{character_id}", response_model=PlayerDataResponse)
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


@router.patch("/me/characters/{character_id}/portrait")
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


@router.patch("/me/characters/{character_id}/profession/prime", response_model=PlayerDataResponse)
async def update_my_character_prime_profession(
    character_id: str, payload: SetPrimeProfessionRequest, address: str = Depends(get_current_address)
):
    """
    Marks one of a character's profession slots as its prime profession -
    the sole slot that receives final-item assembly-bonus XP on finishing a
    blueprint-gated item (see backend.crafting.finish_craft). Called from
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


@router.patch("/me/characters/{character_id}/in-adventure")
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


@router.patch("/me/characters/{character_id}/resting")
async def update_my_character_resting(
    character_id: str, payload: SetRestingRequest, address: str = Depends(get_current_address)
):
    """Toggle resting state for a character currently in adventure."""
    result = await set_resting(address, character_id, payload.resting, payload.location)
    if result is None:
        raise HTTPException(status_code=400, detail="Character not found or not in adventure")
    return {"ok": True}


@router.get("/me/soul-slots")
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


@router.get("/me/soul-slots/{slot_number}/starter-kit-claimed")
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


@router.get("/me/soul-slots/stars")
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
