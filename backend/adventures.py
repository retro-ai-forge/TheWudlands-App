"""
Running adventures: a party of characters playing one Twine story.

Every container is stateless (Cloud Run may serve each request from a
different one), so the database is the only source of truth for a run.

Collections
-----------
adventure_sessions  One doc per RUNNING adventure. Holds the party (`members`),
                    the pinned story version, and the progress: current
                    `passage`, the SugarCube variables (`vars`), and a step
                    counter `seq`. Removed once the adventure is over.
adventure_log       One write-once doc per finished adventure (same `_id` as
                    the session it came from): who played, how it ended.
story_history       What each hero did with each story (backend.story_history):
                    done, how it ended the last time, a free story's marks.
twine_shelf         The Library's shelf entry of each live story: `plays`
                    counts its runs, once each, as they end.
story_snapshots     Immutable copy of a story version (passages + the step
                    graph), shared by every session that plays that version.
                    A story edited or resubmitted mid-run can't strand a party
                    on a scene that no longer exists.
story_plays         Runs a player has left of one story (`remaining`), plus the
                    sessions currently holding a run (`open`). See "Run counter".

Each member character points back at its session through
`availability.adventure` = {sessionId, storyId, title}, on both the character
doc and its `player_characters` summary entry - so the soul preview can group
characters by adventure, and any member leads to the run.

Session lifecycle
-----------------
    starting -> active -> ending -> done -> (deleted, logged)

starting  Session doc written, members being claimed one by one. A claim is
          a conditional update that only succeeds while the character is
          free, so a character can never be in two runs. If a claim fails,
          the already-claimed members are released and the session deleted.
active    Steps are recorded. Each step is a conditional update on `seq`,
          so a double click, a second tab, or a retried request can never
          apply twice or out of order.
ending    An ending (or LastResort) was reached. The log is written and each
          member released; a member's release and its outcome counters are
          one conditional write, so retries never count twice.
done      Every member released; the session doc is deleted next.

Run counter
-----------
A story's `$meta_access` decides how players get runs of it:
    free   no counter - play as often as you like
    trial  every player starts with 1 run; buying adds RUNS_PER_PURCHASE
    paid   every player starts with 0 runs; buying adds RUNS_PER_PURCHASE
Starting takes a run (refused at 0). Ending at `finished` (any success or
failure, also one of the Retreat story) keeps it spent; ending at LastResort (`aborted`, a platform fault) or a start that
fails part-way gives it back. Taking and returning are conditional single-doc
writes keyed on the session id in `open`, so retries never charge or refund
twice. Charging at start (not at the end) also stops one remaining run from
being played in two tabs at once.

No multi-document transactions are used (Firestore's MongoDB layer is not
relied on for them). Instead every step above is safe to repeat, and
`recover_adventures` finishes whatever a crashed request left half done.
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from backend import condition, food, foraging, legend, story_history
from backend.character import is_alive
from backend.db import find_one_and_update_checked, get_database
from backend.story_rules import ending_kind
from backend.twine_graph import (
    LAST_RESORT_PASSAGE,
    RETREAT_PASSAGE,
    build_story_graph,
    step_allowed,
)

logger = logging.getLogger(__name__)

# Hard party-size cap, whatever a story declares in $meta_maxCharNum.
MAX_PARTY_SIZE = 4

# Size cap on the stored SugarCube variables (serialised JSON).
MAX_VARS_BYTES = 64 * 1024

# How many recent passage names the session keeps in `trail`.
TRAIL_LENGTH = 50

# A session still "starting" after this long was abandoned by a crashed request.
STALE_START = timedelta(minutes=2)

# Variables the server owns. Sent to the client in `serverVars`; never accepted
# back from it.
SERVER_VARS = ("char", "lead")

ACTIVE_STATUSES = ("starting", "active")

# The runs a story starts with by its $meta_access (free / trial / paid, required on submit).
INITIAL_RUNS = {"trial": 1, "paid": 0}
RUNS_PER_PURCHASE = 3


class AdventureError(Exception):
    """A request that can't be carried out; `status_code` maps to HTTP."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class StepConflict(Exception):
    """A step was based on stale state. Carries the current view to resync to."""

    def __init__(self, view: Optional[dict]):
        super().__init__("Adventure state has moved on - resync and retry")
        self.view = view


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Story snapshots ─────────────────────────────────────────────────────────

# Snapshots never change, so each container can cache their graphs freely.
_GRAPH_CACHE: dict = {}
_GRAPH_CACHE_SIZE = 256


def _story_access(metadata: dict) -> str:
    """free / trial / paid: every live story has it (the submit check requires it)."""
    return metadata["meta_access"]


def _max_party(metadata: dict) -> int:
    value = metadata.get("meta_maxCharNum")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return min(value, MAX_PARTY_SIZE)
    return MAX_PARTY_SIZE


async def _live_story(db, story_author: str, story_id: str, projection=None) -> Optional[dict]:
    """A live story: one that passed review (twine_live, `_id` = story id).
    Submitted stories are only reviewable, never playable."""
    return await db.twine_live.find_one({"_id": story_id, "address": story_author}, projection)


async def _snapshot_story(db, story_author: str, story_id: str) -> dict:
    """Pin the current version of a story and return its snapshot doc."""
    live = await _live_story(db, story_author, story_id)
    if not live:
        raise AdventureError("Story not found or not playable", 404)

    passages = live.get("passages", [])
    story_data = live.get("storyData", {})
    digest = hashlib.sha256(
        json.dumps({"p": passages, "s": story_data}, sort_keys=True, default=str).encode()
    ).hexdigest()[:16]
    snapshot_id = f"{story_author}:{story_id}:{digest}"

    graph = build_story_graph(passages, story_data)
    if not graph["start"]:
        raise AdventureError("Story has no start passage", 422)

    metadata = live.get("metadata", {})
    snapshot = {
        "storyAuthor": story_author,
        "storyId": story_id,
        "title": str(metadata.get("meta_title") or live.get("name") or story_id),
        # The picture its StoryInit names (None without one): the soul slots
        # show each party under it.
        "coverImage": live["coverImage"],
        "maxCharNum": _max_party(metadata),
        "storyData": story_data,
        "passages": passages,
        # Stored as JSON text: passage names become dict keys, and may hold
        # characters ('.', leading '$') that aren't valid document field names.
        "graph": json.dumps(graph),
        "createdAt": _now(),
    }
    await db.story_snapshots.update_one(
        {"_id": snapshot_id}, {"$setOnInsert": snapshot}, upsert=True
    )
    _cache_graph(snapshot_id, graph)
    # Access is read from the live story doc each start (not stored in the
    # snapshot), so a change to $meta_access applies to the next run.
    return {"_id": snapshot_id, **snapshot, "graph": graph, "access": _story_access(metadata)}


def _cache_graph(snapshot_id: str, graph: dict) -> None:
    if len(_GRAPH_CACHE) >= _GRAPH_CACHE_SIZE:
        _GRAPH_CACHE.clear()
    _GRAPH_CACHE[snapshot_id] = graph


async def _story_graph(db, snapshot_id: str) -> dict:
    graph = _GRAPH_CACHE.get(snapshot_id)
    if graph is None:
        snapshot = await db.story_snapshots.find_one({"_id": snapshot_id}, {"graph": 1})
        if not snapshot:
            raise AdventureError("Story version for this adventure is missing", 500)
        graph = json.loads(snapshot["graph"])
        _cache_graph(snapshot_id, graph)
    return graph


# ── Run counter ─────────────────────────────────────────────────────────────

def _plays_key(address: str, story_author: str, story_id: str) -> dict:
    return {"address": address, "storyAuthor": story_author, "storyId": story_id}


async def _ensure_plays(db, key: dict, access: str) -> None:
    """Create the player's counter for a story on first use, at its starting runs."""
    try:
        await db.story_plays.update_one(
            key,
            {"$setOnInsert": {
                "remaining": INITIAL_RUNS.get(access, 0),
                "open": [],
                "createdAt": _now(),
            }},
            upsert=True,
        )
    except DuplicateKeyError:
        pass  # a concurrent request created it first


async def _take_run(db, session: dict, access: str) -> bool:
    """Spend one run on this session. False if none are left."""
    key = _plays_key(session["address"], session["storyAuthor"], session["storyId"])
    await _ensure_plays(db, key, access)
    result = await db.story_plays.update_one(
        {**key, "remaining": {"$gte": 1}, "open": {"$ne": session["_id"]}},
        {
            "$inc": {"remaining": -1},
            "$push": {"open": session["_id"]},
            "$set": {"updatedAt": _now()},
        },
    )
    return result.modified_count == 1


async def _return_run(db, session: dict) -> None:
    """Give back the run this session took (a fault or a failed start)."""
    key = _plays_key(session["address"], session.get("storyAuthor"), session.get("storyId"))
    await db.story_plays.update_one(
        {**key, "open": session["_id"]},
        {
            "$inc": {"remaining": 1},
            "$pull": {"open": session["_id"]},
            "$set": {"updatedAt": _now()},
        },
    )


async def _settle_run(db, session: dict) -> None:
    """The run counted: stop tracking it as open, keep it spent."""
    key = _plays_key(session["address"], session.get("storyAuthor"), session.get("storyId"))
    await db.story_plays.update_one(
        {**key, "open": session["_id"]},
        {"$pull": {"open": session["_id"]}, "$set": {"updatedAt": _now()}},
    )


async def story_runs(address: str, story_author: str, story_id: str) -> dict:
    """How the player can play a story: its access type and runs left.

    `remaining` is None for free stories (no limit).
    """
    db = get_database()
    live = await _live_story(db, story_author, story_id, {"metadata": 1})
    if live is None:
        raise AdventureError("Story not found", 404)
    access = _story_access(live.get("metadata", {}))
    if access == "free":
        return {"access": access, "remaining": None}
    plays = await db.story_plays.find_one(
        _plays_key(address, story_author, story_id), {"remaining": 1}
    )
    remaining = plays["remaining"] if plays else INITIAL_RUNS.get(access, 0)
    return {"access": access, "remaining": remaining}


async def grant_runs(
    address: str, story_author: str, story_id: str, runs: int = RUNS_PER_PURCHASE
) -> dict:
    """Add runs after a purchase. Called by the payment flow (not built yet)."""
    if runs < 1:
        raise AdventureError("runs must be at least 1")
    db = get_database()
    live = await _live_story(db, story_author, story_id, {"metadata": 1})
    if live is None:
        raise AdventureError("Story not found", 404)
    access = _story_access(live.get("metadata", {}))
    if access == "free":
        raise AdventureError("This story is free - there is nothing to buy")
    key = _plays_key(address, story_author, story_id)
    await _ensure_plays(db, key, access)
    plays = await find_one_and_update_checked(
        db.story_plays,
        key,
        {"$inc": {"remaining": runs}, "$set": {"updatedAt": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    return {"access": access, "remaining": plays["remaining"]}


# ── Character <-> session links ─────────────────────────────────────────────

def _adventure_stub(session: dict) -> dict:
    """The back-pointer each member carries in availability.adventure."""
    return {
        "sessionId": session["_id"],
        "storyId": session["storyId"],
        "title": session["title"],
        "coverImage": session["coverImage"],
    }


async def _sync_pc(db, address: str, character_id: str, char_doc: dict) -> None:
    """Mirror a character's adventure state into its player_characters entry.

    Copied from the character doc (the authority) rather than applied as a
    delta, so running it twice - or after a crash - always converges.
    """
    pc = await db.player_characters.find_one(
        {"address": address, "characters.characterId": character_id}, {"characters": 1}
    )
    if not pc:
        return
    entry = next(e for e in pc["characters"] if e.get("characterId") == character_id)
    availability = char_doc.get("availability", {})
    in_adventure = bool(availability.get("inAdventure"))
    resting = bool(availability.get("resting"))

    status = [s for s in entry.get("status", []) if s not in ("free", "adventuring", "resting")]
    status.insert(0, "adventuring" if in_adventure else "free")
    if resting:
        status.append("resting")

    await db.player_characters.update_one(
        {"address": address, "characters.characterId": character_id},
        {"$set": {
            "characters.$.status": status,
            "characters.$.availability": {
                "inAdventure": in_adventure,
                "resting": resting,
                "restLocation": availability.get("restLocation"),
                "adventure": availability.get("adventure"),
            },
        }},
    )


def _pc_in_sync(entry: dict, char_doc: dict) -> bool:
    char_av = char_doc.get("availability", {})
    pc_av = entry.get("availability", {})
    return (
        bool(pc_av.get("inAdventure")) == bool(char_av.get("inAdventure"))
        and (pc_av.get("adventure") or None) == (char_av.get("adventure") or None)
    )


async def _claim_character(db, address: str, character_id: str, stub: dict) -> Optional[dict]:
    """Put a free character into the session. None if it isn't free (anymore)."""
    doc = await find_one_and_update_checked(
        db.characters,
        {
            "address": address,
            "id": character_id,
            "availability.inAdventure": {"$ne": True},
            "availability.adventure": None,
        },
        {"$set": {
            "availability.inAdventure": True,
            "availability.adventure": stub,
            "availability.resting": False,
            "availability.restLocation": None,
        }},
        return_document=ReturnDocument.AFTER,
    )
    if doc is not None:
        await _sync_pc(db, address, character_id, doc)
        await condition.pause_healing(address, character_id, db)  # no healing while out
    return doc


async def _run_legend(db, session: dict, address: str, character_id: str, moment: str, changes) -> None:
    """The platform's Legend for a run (legend-rules.json "adventure" and
    "runs"): `moment` "start" (Renown) or "end" (Courage or Cowardice). The
    caller calls it once per member and moment. A free story gives each
    moment once per hero ever: the mark (story_history freeLegend.<moment>)
    is set first, conditionally, and only the write that set it adds the
    points - so replaying a free story never farms it. Best effort: the run
    goes on either way. A session started before access was stored counts
    as free."""
    story_id = session.get("storyId") or ""
    if session.get("access", "free") == "free":
        if not story_id or not await story_history.mark_free_legend(
            db, address, character_id, story_id, moment, _now()
        ):
            return
    try:
        await legend.change_legend(address, character_id, changes)
    except Exception:
        logger.exception("adventure %s: Legend (%s) for %s not added", session.get("_id"), moment, character_id)


async def _count_run_away(db, session: dict) -> None:
    """Count running away for every member, once: the moment the party clicks
    Run away (the step from the main story onto Retreat marks the session
    `ranAway`, record_step). Each member's write is conditional on its
    adventure link not being marked yet, so calling this again - a retried
    click, the run's end, recovery after a crash between the two writes -
    never counts twice; a loop back to Retreat inside the Retreat story never
    gets here. The write that counts it also adds the member's Cowardice
    (legend.RUN_AWAY, _run_legend), unless the member is dead."""
    for member in session.get("members", []):
        doc = await find_one_and_update_checked(
            db.characters,
            {
                "address": member["address"],
                "id": member["characterId"],
                "availability.adventure.sessionId": session["_id"],
                "availability.adventure.ranAway": {"$ne": True},
            },
            {"$set": {"availability.adventure.ranAway": True}, "$inc": {"stats.adventureRunAway": 1}},
            return_document=ReturnDocument.AFTER,
        )
        if doc is not None:
            await _sync_pc(db, member["address"], member["characterId"], doc)
            if is_alive(doc["vitalStatus"]):
                await _run_legend(db, session, member["address"], member["characterId"], "end", legend.RUN_AWAY)


async def _ending_of(db, session: dict) -> Optional[str]:
    """How a finished run ended: "success" or "failure" - what the ending scene's $isEnding
    says in the step graph; when its <<if>> branches end differently, the value the story
    set (its vars). Running away always ends in a failure. None when it can't be told."""
    if session.get("ranAway"):
        return "failure"
    graph = await _story_graph(db, session["storyVersion"])
    values = graph["endingValues"].get(session["endingPassage"], [])
    kinds = {ending_kind(v) for v in values} & {"success", "failure"}
    if len(kinds) == 1:
        return next(iter(kinds))
    try:
        told = ending_kind(json.loads(session.get("vars") or "{}").get("isEnding"))
    except (ValueError, AttributeError):
        told = None
    # The vars came with the step into the scene, so they may not hold its own <<set>> yet:
    # the step graph is what counts (the engine, once it plays, reports the ending).
    return told if told in kinds else None


async def _release_character(
    db, address: str, character_id: str, session_id: str,
    outcome: Optional[str] = None, story_id: Optional[str] = None,
    ran_away: bool = False, ending: Optional[str] = None, ended_at: Optional[str] = None,
    session: Optional[dict] = None,
) -> None:
    """Take a character out of a session and apply the run's outcome to it.

    The release and the outcome counters are one conditional write on the
    character still pointing at this session - repeating it is a no-op. The
    camp (temporary adventure storage) is discarded once the character is
    out, as when an adventure is ended by hand.

    Counters: a run whose party chose Retreat (`ran_away`) was counted as
    run away the moment they clicked it (_count_run_away) and never counts as
    finished too - the stats tab's Stalwart/Craven bar adds the two up; any
    other ending counts as finished. The first run of a story to end for the
    hero, stood or ran, also counts the story in stats.adventureStories (the
    tab's Adventures: different stories, never a replay),
    marked on story_history first (counts_as_new_story) so it counts once. Every ending, the Retreat story's
    failures too, marks the story done for the hero and keeps how the hero
    ended it (the last time): story_history's `finishedAt` and `ending`
    {ending: success|failure, ran, died, at} - `died`: dead when released.
    Written just before the release, while the character still points at
    the session, so a crash between the two is made up by the recovery.
    A living member who stood to the end gains Courage (legend.RUN_STOOD,
    _run_legend; given the `session`), only on the release that happened.

    Food (backend.food), only for a real ending (finished - not a failed
    start, a recovered orphan or a platform fault): every preserved
    stack in the bags goes in that same write; a ration is used up afterwards
    with its loss chance - both only on the release that actually happened.
    Each member's provisions (ration / preserved / none) are written to the
    adventure log.
    """
    food_unset: dict = {}
    ration_path: Optional[str] = None
    provisions: Optional[str] = None
    new_story = False
    if outcome == "finished":
        before = await db.characters.find_one(
            {"address": address, "id": character_id, "availability.adventure.sessionId": session_id}
        )
        food_unset, ration_path, provisions = food.adventure_end(before or {})
        if before is not None and story_id:
            await story_history.record_ending(
                db, address, character_id, story_id, ended_at,
                {"ending": ending, "ran": ran_away, "died": not is_alive(before["vitalStatus"]), "at": ended_at}
                if ending else None,
            )
            new_story = await story_history.counts_as_new_story(db, address, character_id, story_id, session_id)
    update: dict = {"$set": {
        "availability.inAdventure": False,
        "availability.adventure": None,
        "availability.resting": False,
        "availability.restLocation": None,
    }}
    inc = {}
    if outcome == "finished" and not ran_away:
        inc["stats.adventureFinished"] = 1
    if new_story:
        inc["stats.adventureStories"] = 1
    if inc:
        update["$inc"] = inc
    if food_unset:
        update["$unset"] = food_unset

    doc = await find_one_and_update_checked(
        db.characters,
        {"address": address, "id": character_id, "availability.adventure.sessionId": session_id},
        update,
        return_document=ReturnDocument.AFTER,
    )
    released = doc is not None
    if doc is None:
        # Already released (a retry), or the character was deleted.
        doc = await db.characters.find_one({"address": address, "id": character_id})
        if doc is None:
            return
    await _sync_pc(db, address, character_id, doc)
    if released:
        if ration_path:
            used = await db.characters.update_one(
                {"address": address, "id": character_id, ration_path: {"$gte": 1}}, {"$inc": {ration_path: -1}}
            )
            if used.modified_count:
                await db.characters.update_one(
                    {"address": address, "id": character_id, ration_path: {"$lte": 0}}, {"$unset": {ration_path: ""}}
                )
        if provisions is not None:
            await db.adventure_log.update_one(
                {"_id": session_id}, {"$set": {f"provisions.{character_id}": provisions}}
            )
        await condition.resume_healing(address, character_id, db)  # back and free: clock restarts
        if (session is not None and outcome == "finished" and not ran_away
                and is_alive(doc["vitalStatus"])):
            await _run_legend(db, session, address, character_id, "end", legend.RUN_STOOD)
    if not doc.get("availability", {}).get("inAdventure"):
        await db.character_camp.delete_one({"address": address, "characterId": character_id})


# ── Views ───────────────────────────────────────────────────────────────────

def _session_view(session: dict, include_vars: bool = True) -> dict:
    view = {
        "sessionId": session["_id"],
        "storyAuthor": session.get("storyAuthor"),
        "storyId": session.get("storyId"),
        "storyVersion": session.get("storyVersion"),
        "title": session.get("title"),
        "members": session.get("members", []),
        "status": session.get("status"),
        "seq": session.get("seq", 0),
        "passage": session.get("passage"),
        "trail": session.get("trail", []),
        "outcome": session.get("outcome"),
        "endingPassage": session.get("endingPassage"),
        "startedAt": session.get("startedAt"),
        "updatedAt": session.get("updatedAt"),
        "endedAt": session.get("endedAt"),
    }
    if include_vars:
        view["vars"] = json.loads(session.get("vars") or "{}")
        view["serverVars"] = session.get("serverVars", {})
    return view


def _log_view(log: dict) -> dict:
    """A finished adventure, shaped like a session view with status "done"."""
    return {
        "sessionId": log["_id"],
        "storyAuthor": log.get("storyAuthor"),
        "storyId": log.get("storyId"),
        "storyVersion": log.get("storyVersion"),
        "title": log.get("title"),
        "members": log.get("members", []),
        "status": "done",
        "seq": log.get("steps", 0),
        "passage": log.get("endingPassage"),
        "trail": log.get("trail", []),
        "outcome": log.get("outcome"),
        "endingPassage": log.get("endingPassage"),
        "startedAt": log.get("startedAt"),
        "updatedAt": log.get("endedAt"),
        "endedAt": log.get("endedAt"),
    }


def _character_var(doc: dict, lead_id: str) -> dict:
    """One entry of the server-injected $char array."""
    return {
        "id": doc.get("id"),
        "firstName": doc.get("firstName"),
        "lastName": doc.get("lastName"),
        "gender": doc.get("gender"),
        "race": doc.get("race"),
        "raceGroup": doc.get("raceGroup"),
        "birthsign": doc.get("birthsign"),
        "vitalStatus": doc["vitalStatus"],
        "attr": doc.get("attr", {}),
        "classes": doc.get("classes", {}),
        "lead": doc.get("id") == lead_id,
    }


# ── Finishing and recovery ──────────────────────────────────────────────────

async def _rollback_start(db, session: dict) -> None:
    """Undo a session that never got all its members: free them, drop it."""
    for member in session.get("members", []):
        await _release_character(db, member["address"], member["characterId"], session["_id"])
    await _return_run(db, session)
    await db.adventure_sessions.delete_one({"_id": session["_id"], "status": "starting"})


async def _finalize(db, session: dict) -> dict:
    """Carry an ending/done session through to logged and deleted.

    Every step is repeatable, so this is also how a crashed finish resumes.
    """
    session_id = session["_id"]
    if session.get("status") == "ending":
        log = {
            "address": session["address"],
            "storyAuthor": session.get("storyAuthor"),
            "storyId": session.get("storyId"),
            "storyVersion": session.get("storyVersion"),
            "title": session.get("title"),
            "members": session.get("members", []),
            "outcome": session.get("outcome"),
            "endingPassage": session.get("endingPassage"),
            "trail": session.get("trail", []),
            "steps": session.get("seq", 0),
            "startedAt": session.get("startedAt"),
            "endedAt": session.get("endedAt"),
        }
        await db.adventure_log.update_one({"_id": session_id}, {"$set": log}, upsert=True)
        # The shelf's run count, once per run: only the write that marks the
        # session counts it, so a resumed finish doesn't count it again.
        counted = await db.adventure_sessions.update_one(
            {"_id": session_id, "status": "ending", "playCounted": {"$exists": False}},
            {"$set": {"playCounted": True}},
        )
        if counted.modified_count:
            await db.twine_shelf.update_one({"_id": session.get("storyId")}, {"$inc": {"plays": 1}})

        # LastResort (a platform fault) doesn't use up the run; any real ending does.
        if session.get("outcome") == "aborted":
            await _return_run(db, session)
        else:
            await _settle_run(db, session)

        if session.get("ranAway"):
            await _count_run_away(db, session)  # in case the click's count was cut off
        ending = await _ending_of(db, session) if session.get("outcome") == "finished" else None
        for member in session.get("members", []):
            await _release_character(
                db, member["address"], member["characterId"], session_id,
                session.get("outcome"), session.get("storyId"), bool(session.get("ranAway")),
                ending, session.get("endedAt"), session,
            )

        await db.adventure_sessions.update_one(
            {"_id": session_id, "status": "ending"},
            {"$set": {"status": "done", "updatedAt": _now()}},
        )

    await db.adventure_sessions.delete_one({"_id": session_id, "status": "done"})
    return _session_view({**session, "status": "done"}, include_vars=False)


async def recover_adventures(address: str) -> None:
    """Finish or undo whatever a crashed request left half done for a player.

    - ending/done sessions are finalized
    - sessions stuck in "starting" are rolled back
    - characters pointing at a session that no longer runs are freed
    - player_characters entries out of step with their character are resynced
    """
    db = get_database()
    now = datetime.now(timezone.utc)

    running: set = set()
    async for session in db.adventure_sessions.find({"address": address}):
        status = session.get("status")
        if status in ("ending", "done"):
            await _finalize(db, session)
        elif status == "starting":
            started = datetime.fromisoformat(session["startedAt"])
            if now - started > STALE_START:
                await _rollback_start(db, session)
            else:
                running.add(session["_id"])
        else:
            running.add(session["_id"])

    pc = await db.player_characters.find_one({"address": address}, {"characters": 1})
    pc_entries = {e.get("characterId"): e for e in (pc or {}).get("characters", [])}

    async for char_doc in db.characters.find({"address": address}, {"id": 1, "availability": 1}):
        character_id = char_doc["id"]
        pointer = (char_doc.get("availability") or {}).get("adventure")
        session_id = (pointer or {}).get("sessionId")
        if pointer and session_id not in running:
            # Re-check: a session started after the scan above is not in
            # `running` yet, and its members must not be freed.
            live = await db.adventure_sessions.find_one({"_id": session_id}, {"status": 1})
            if live is None:
                await _release_character(db, address, character_id, session_id)
                continue
        entry = pc_entries.get(character_id)
        if entry is not None and not _pc_in_sync(entry, char_doc):
            await _sync_pc(db, address, character_id, char_doc)


# ── Public API ──────────────────────────────────────────────────────────────

async def start_adventure(
    address: str,
    story_author: str,
    story_id: str,
    character_ids: List[str],
    lead_id: Optional[str] = None,
) -> dict:
    """Send a party of the player's characters into a story.

    `character_ids` is the marching order. The lead defaults to the first.
    """
    db = get_database()
    await recover_adventures(address)

    if not character_ids:
        raise AdventureError("Choose at least one character")
    if len(set(character_ids)) != len(character_ids):
        raise AdventureError("A character can only be in the party once")
    lead_id = lead_id or character_ids[0]
    if lead_id not in character_ids:
        raise AdventureError("The lead must be one of the party")

    snapshot = await _snapshot_story(db, story_author, story_id)
    if len(character_ids) > snapshot["maxCharNum"]:
        raise AdventureError(f"This story allows at most {snapshot['maxCharNum']} characters")

    # Friendly up-front checks. The conditional claims below are the real guard.
    docs = {}
    async for doc in db.characters.find({"address": address, "id": {"$in": character_ids}}):
        docs[doc["id"]] = doc
    now_dt = datetime.now(timezone.utc)
    for character_id in character_ids:
        doc = docs.get(character_id)
        if doc is None:
            raise AdventureError("Character not found", 404)
        name = doc.get("firstName") or character_id
        availability = doc.get("availability", {})
        if condition.is_dead(doc):
            raise AdventureError(f"{name} sleeps among the dead. No road calls to one who no longer draws breath.", 409)
        if availability.get("inAdventure") or availability.get("adventure"):
            raise AdventureError(f"{name} is already on an adventure", 409)
        active_craft = (doc.get("crafting") or {}).get("activeCraft")
        if active_craft and datetime.fromisoformat(active_craft["readyAt"]) > now_dt:
            raise AdventureError(f"{name} is still crafting", 409)
        if foraging.forage_active(doc, now_dt):
            raise AdventureError(f"{name} is out foraging", 409)

    now = _now()
    graph = snapshot["graph"]
    session = {
        "_id": uuid.uuid4().hex,
        "address": address,
        "storyAuthor": story_author,
        "storyId": story_id,
        "storyVersion": snapshot["_id"],
        "title": snapshot["title"],
        "coverImage": snapshot["coverImage"],
        "access": snapshot["access"],  # free stories give the run's Legend once per hero (_run_legend)
        "members": [
            {"address": address, "characterId": cid, "lead": cid == lead_id}
            for cid in character_ids
        ],
        "status": "starting",
        "seq": 0,
        "passage": graph["start"],
        "prevPassage": None,
        "trail": [graph["start"]],
        "vars": "{}",
        "serverVars": {},
        "startedAt": now,
        "updatedAt": now,
    }
    await db.adventure_sessions.insert_one(session)

    if snapshot["access"] != "free" and not await _take_run(db, session, snapshot["access"]):
        await db.adventure_sessions.delete_one({"_id": session["_id"], "status": "starting"})
        raise AdventureError("No runs of this story left - buy more to play it again", 402)

    stub = _adventure_stub(session)
    claimed: dict = {}
    for character_id in character_ids:
        doc = await _claim_character(db, address, character_id, stub)
        if doc is None:
            await _rollback_start(db, session)
            name = docs[character_id].get("firstName") or character_id
            raise AdventureError(f"{name} is no longer available", 409)
        claimed[character_id] = doc

    server_vars = {
        "char": [_character_var(claimed[cid], lead_id) for cid in character_ids],
        "lead": lead_id,
    }
    active = await find_one_and_update_checked(
        db.adventure_sessions,
        {"_id": session["_id"], "status": "starting"},
        {"$set": {"status": "active", "serverVars": server_vars, "updatedAt": _now()}},
        return_document=ReturnDocument.AFTER,
    )
    if active is None:
        # Rolled back underneath us by recovery - treat as a failed start.
        await _rollback_start(db, session)
        raise AdventureError("The adventure could not be started - try again", 409)

    # Setting out is seen: Renown for every member up to its cap (legend.ADVENTURE_START),
    # only once the start stands; a free story once per hero. Best effort - the adventure
    # has started either way.
    for character_id in character_ids:
        await _run_legend(db, active, address, character_id, "start", legend.ADVENTURE_START)
    return _session_view(active)


async def list_adventures(address: str) -> List[dict]:
    """The player's running adventures (no variables - see get_adventure)."""
    db = get_database()
    await recover_adventures(address)
    sessions = []
    async for session in db.adventure_sessions.find(
        {"address": address, "status": {"$in": list(ACTIVE_STATUSES)}}
    ):
        sessions.append(_session_view(session, include_vars=False))
    sessions.sort(key=lambda s: s.get("startedAt") or "")
    return sessions


async def get_adventure(address: str, session_id: str) -> dict:
    """Full state of one adventure, to resume it (e.g. after a reload).

    A finished adventure comes back from the log with status "done".
    """
    db = get_database()
    session = await db.adventure_sessions.find_one({"_id": session_id, "address": address})
    if session is not None:
        if session.get("status") in ("ending", "done"):
            return await _finalize(db, session)
        return _session_view(session)
    log = await db.adventure_log.find_one({"_id": session_id, "address": address})
    if log is not None:
        return _log_view(log)
    raise AdventureError("Adventure not found", 404)


async def get_adventure_story(address: str, session_id: str) -> dict:
    """The pinned story version a running adventure plays."""
    db = get_database()
    session = await db.adventure_sessions.find_one(
        {"_id": session_id, "address": address}, {"storyVersion": 1}
    )
    if session is None:
        raise AdventureError("Adventure not found", 404)
    snapshot = await db.story_snapshots.find_one(
        {"_id": session["storyVersion"]},
        {"title": 1, "storyData": 1, "passages": 1, "storyId": 1, "storyAuthor": 1},
    )
    if snapshot is None:
        raise AdventureError("Story version for this adventure is missing", 500)
    return {
        "storyVersion": snapshot["_id"],
        "storyId": snapshot.get("storyId"),
        "storyAuthor": snapshot.get("storyAuthor"),
        "title": snapshot.get("title"),
        "storyData": snapshot.get("storyData", {}),
        "passages": snapshot.get("passages", []),
    }


def _clean_vars(story_vars) -> str:
    """Validate the client's SugarCube variables and serialise them."""
    if story_vars is None:
        story_vars = {}
    if not isinstance(story_vars, dict):
        raise AdventureError("vars must be an object")
    cleaned = {k: v for k, v in story_vars.items() if k not in SERVER_VARS}
    encoded = json.dumps(cleaned, separators=(",", ":"))
    if len(encoded.encode()) > MAX_VARS_BYTES:
        raise AdventureError(f"Story variables exceed {MAX_VARS_BYTES // 1024} KB", 413)
    return encoded


def _is_replay(session: dict, seq: int, from_passage: str, to_passage: str) -> bool:
    """The step was already applied (a retry of a request whose reply was lost)."""
    return (
        session.get("seq") == seq + 1
        and session.get("passage") == to_passage
        and session.get("prevPassage") == from_passage
    )


async def record_step(
    address: str,
    session_id: str,
    seq: int,
    from_passage: str,
    to_passage: str,
    story_vars: Optional[dict] = None,
) -> dict:
    """Record the party moving from one scene to the next.

    `seq` is the step counter the client last saw. The step only applies if
    the session is still at that `seq` and on `from_passage` - otherwise
    StepConflict carries the current state for the client to resync to.
    Reaching an ending (or LastResort) finishes the adventure in the same call;
    the returned view then has status "done" and the outcome.
    """
    db = get_database()
    session = await db.adventure_sessions.find_one({"_id": session_id, "address": address})
    if session is None:
        log = await db.adventure_log.find_one({"_id": session_id, "address": address})
        if log is not None:
            view = _log_view(log)
            if log.get("steps") == seq + 1 and log.get("endingPassage") == to_passage:
                return view  # replay of the step that ended it
            raise StepConflict(view)
        raise AdventureError("Adventure not found", 404)

    status = session.get("status")
    if status in ("ending", "done"):
        view = await _finalize(db, session)
        if _is_replay(session, seq, from_passage, to_passage):
            return view
        raise StepConflict(view)
    if status != "active":
        raise StepConflict(_session_view(session))
    if _is_replay(session, seq, from_passage, to_passage):
        if session.get("ranAway"):
            await _count_run_away(db, session)  # in case the first click's count was cut off
        return _session_view(session)
    if seq != session.get("seq") or from_passage != session.get("passage"):
        raise StepConflict(_session_view(session))

    graph = await _story_graph(db, session["storyVersion"])
    if not step_allowed(graph, from_passage, to_passage):
        raise AdventureError(f"'{to_passage}' can't be reached from '{from_passage}'")

    vars_json = _clean_vars(story_vars)
    outcome = "aborted" if to_passage == LAST_RESORT_PASSAGE else graph["endings"].get(to_passage)

    now = _now()
    changes = {
        "passage": to_passage,
        "prevPassage": from_passage,
        "seq": seq + 1,
        "vars": vars_json,
        "trail": (session.get("trail", []) + [to_passage])[-TRAIL_LENGTH:],
        "updatedAt": now,
    }
    # Clicking Run away (from the main story onto Retreat) is running away:
    # marked in the same conditional write as the step, and counted for the
    # members right after it (_count_run_away). A way back to Retreat inside
    # the Retreat story comes from a Retreat scene, so it never counts again.
    if to_passage == RETREAT_PASSAGE and from_passage in graph["mainScenes"]:
        changes["ranAway"] = True
    if outcome:
        changes.update({
            "status": "ending",
            "outcome": outcome,
            "endingPassage": to_passage,
            "endedAt": now,
        })

    updated = await find_one_and_update_checked(
        db.adventure_sessions,
        {
            "_id": session_id,
            "address": address,
            "status": "active",
            "seq": seq,
            "passage": from_passage,
        },
        {"$set": changes},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        # Someone else moved the session on between our read and write.
        current = await db.adventure_sessions.find_one({"_id": session_id, "address": address})
        if current is not None and _is_replay(current, seq, from_passage, to_passage):
            if current.get("status") in ("ending", "done"):
                return await _finalize(db, current)
            return _session_view(current)
        raise StepConflict(_session_view(current) if current else None)

    if changes.get("ranAway"):
        await _count_run_away(db, updated)
    if outcome:
        return await _finalize(db, updated)
    return _session_view(updated)
