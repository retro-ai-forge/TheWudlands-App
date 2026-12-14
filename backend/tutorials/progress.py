"""Every check by its name in data/tutorials.json (CHECKS), and a player's
progress: attempt, reset, the stars and claiming them (see the package's docstring)."""

from typing import Optional

from backend import sky
from backend.character import is_alive
from backend.db import get_database, transactional
from backend.tutorials import set1_easy_peasy, set2_paths_and_chance, set2_pictures_and_style, set3_ready_for_wudlands
from backend.tutorials.common import (
    _ORDER, _TUTORIALS, NO_WAY_BACK_FROM, START_SCENE, STORY_GENRES, _no_start, _no_way_back, _now, _step, _story, _tutorial, star_story_id,
)
from backend.tutorials.set3_ready_for_wudlands import WALLET_HOW, _key_only

# Every check by its name in data/tutorials.json. Each: (address, the tutorial's
# saved state, the step's check, the story id the editor sent or None) ->
# (problems, the story it read or None, state to keep when the step is earned).
# No problems = the step passes.
CHECKS = {
    **set1_easy_peasy.CHECKS,
    **set2_pictures_and_style.CHECKS,
    **set2_paths_and_chance.CHECKS,
    **set3_ready_for_wudlands.CHECKS,
}

for _a_set, _one, _place in _TUTORIALS.values():
    for _s in _one["steps"]:
        if _s["check"]["kind"] not in CHECKS:
            raise ValueError(f"tutorials.json: unknown check {_s['check']['kind']!r} in {_one['id']}/{_s['id']}")


# Quest 4 and every quest after it: no way back to Start anywhere in the story.
_NO_WAY_BACK = {t["id"] for t in _ORDER[next(i for i, t in enumerate(_ORDER) if t["id"] == NO_WAY_BACK_FROM):]}


# ── Progress ───────────────────────────────────────────────────────────────

def _next_open(tutorial: dict, state: dict) -> Optional[dict]:
    done = state.get("steps") or {}
    return next((s for s in tutorial["steps"] if s["id"] not in done), None)


def _blocking_tutorial(tutorial_id: str, tutorials: dict) -> Optional[dict]:
    """The earlier tutorial still to finish, if any: the quests go in order
    across the sets too (Quest 9, the first of Storyteller, after Quest 8)."""
    for earlier in _ORDER[:next(i for i, t in enumerate(_ORDER) if t["id"] == tutorial_id)]:
        if not (tutorials.get(earlier["id"]) or {}).get("finishedAt"):
            return earlier
    return None


def _public(doc: Optional[dict]) -> dict:
    tutorials = (doc or {}).get("tutorials") or {}
    return {
        "tutorials": {
            tid: {
                "steps": dict(t.get("steps") or {}),
                "seen": dict(t.get("seen") or {}),
                "finishedAt": t.get("finishedAt"),
                "star": bool(t.get("starAt")),
                "claimedBy": t.get("claimedBy"),
            }
            for tid, t in tutorials.items() if tid in _TUTORIALS
        }
    }


async def progress(address: str) -> dict:
    """What the player has done: per tutorial the steps earned (with when),
    what the story steps saw, and when it was finished."""
    return _public(await get_database().tutorial_progress.find_one({"_id": address}))


@transactional
async def attempt(address: str, tutorial_id: str, step_id: str, story_id: Optional[str] = None) -> dict:
    """Check a step for the player and earn it if it is their next open one.
    Raises UnknownTutorial for a tutorial or step that doesn't exist."""
    the_set, tutorial, _ = _tutorial(tutorial_id)
    step = _step(tutorial, step_id)
    db = get_database()
    doc = await db.tutorial_progress.find_one({"_id": address}) or {}
    tutorials = doc.get("tutorials") or {}
    state = tutorials.get(tutorial_id) or {}
    done = step_id in (state.get("steps") or {})
    result = {
        "tutorial": tutorial_id, "step": step_id, "passed": False, "credited": False, "done": done,
        "problems": [], "story": None, "finished": False, "star": False,
    }

    if not done:
        blocking = _blocking_tutorial(tutorial_id, tutorials)
        if blocking is not None:
            result["problems"] = [f"Finish \"{blocking['title']}\" first - the quests go in order."]
            result["progress"] = _public(doc)
            return result
        if the_set.get("walletNeeded") and await _key_only(address):
            result["problems"] = [f"\"{the_set['title']}\" needs a wallet - this account came in with a free login. "
                                  f"{WALLET_HOW}"]
            result["progress"] = _public(doc)
            return result
        next_step = _next_open(tutorial, state)
        if next_step is not None and next_step["id"] != step_id:
            result["problems"] = [f"Finish \"{next_step['title']}\" first - the steps go in order."]
            result["progress"] = _public(doc)
            return result

    problems, story, keep = await CHECKS[step["check"]["kind"]](address, state, step["check"], story_id)
    if story and tutorial_id in _NO_WAY_BACK:
        # From Quest 4 on: a missing Start first (in the step's own words if it has them), then
        # the step's own problems, then a way back to Start.
        found = await _story(address, story["storyId"]) or {}
        missing = _no_start(found)
        if missing and not any(p.startswith(f"No scene is called {START_SCENE}") for p in problems):
            problems = missing
        problems = problems or _no_way_back(found)
    result.update(passed=not problems, problems=problems, story=story)
    if problems or done:
        result["progress"] = _public(doc)
        return result

    now = _now()
    base = f"tutorials.{tutorial_id}"
    update = {"address": address, f"{base}.steps.{step_id}": now}
    if "story" in keep:
        update[f"{base}.story"] = keep["story"]
    if story is not None:
        update[f"{base}.seen.{step_id}"] = story
    # Only the first time: a step added to a quest later (Quest 6's Step Back, 2026-12-16)
    # is open again for those who finished it, and earning it gives no second star.
    finished = not state.get("finishedAt") and \
        _next_open(tutorial, {"steps": {**(state.get("steps") or {}), step_id: now}}) is None
    if finished:
        # The star is earned now but reaches the sky only when a hero claims it
        # (claim_open_stars), so a waiting one lights no figure and can't be lost to a grey set.
        update[f"{base}.finishedAt"] = now
        update[f"{base}.starAt"] = now
        result.update(finished=True, star=True)
    await db.tutorial_progress.update_one({"_id": address}, {"$set": update}, upsert=True)
    result["credited"] = True
    result["progress"] = _public(await db.tutorial_progress.find_one({"_id": address}))
    return result


class TutorialFinished(ValueError):
    """A finished tutorial can't be started over."""


async def reset(address: str, tutorial_id: str) -> dict:
    """Start a tutorial over: forget its earned steps, the story it remembered and what its
    steps saw - the one exception to "a step once earned is never taken back", and only the
    player's own choice (Quest 2's Reset button). Only before the tutorial is finished: steps
    earn nothing until the last one, so nothing of value is lost, while a finished quest keeps
    its record and its star (finishing again would record the star twice). Quest 2 needs it:
    a player who lost the exported story could otherwise never pass Import Over It.
    Raises UnknownTutorial / TutorialFinished. One document, one conditional write."""
    _tutorial(tutorial_id)
    db = get_database()
    base = f"tutorials.{tutorial_id}"
    result = await db.tutorial_progress.update_one(
        {"_id": address, f"{base}.finishedAt": None},
        {"$unset": {f"{base}.steps": "", f"{base}.seen": "", f"{base}.story": ""}},
    )
    doc = await db.tutorial_progress.find_one({"_id": address})
    if not result.modified_count and (((doc or {}).get("tutorials") or {}).get(tutorial_id) or {}).get("finishedAt"):
        raise TutorialFinished("This quest is finished - it can't be started over.")
    return _public(doc)


class HeroCannotClaim(LookupError):
    """No such hero of the player's, or one who has died."""


@transactional
async def claim_open_stars(address: str, character_id: str) -> dict:
    """Give every waiting quest star (finished, not yet claimed) to one of the player's
    heroes: placed in the sky now as a success of that hero's, here `claimedBy`. All at
    once; nothing waiting is no error (an empty `claimed`). A key account no wallet has signed
    in for gives at most `key_accounts.QUEST_STARS_WITHOUT_WALLET` (16) quest stars in all,
    oldest quest first; the rest keep waiting (`left`) until a wallet signs in - none lost.
    Raises HeroCannotClaim for a hero that isn't the player's, or is dead."""
    from backend import key_accounts

    db = get_database()
    hero = await db.characters.find_one({"address": address, "id": character_id}, {"vitalStatus": 1})
    if hero is None:
        raise HeroCannotClaim("No such hero")
    if not is_alive(hero["vitalStatus"]):
        raise HeroCannotClaim("A hero who has died can't take the stars")
    doc = await db.tutorial_progress.find_one({"_id": address}) or {}
    done = doc.get("tutorials") or {}
    order = [t["id"] for t in _ORDER]
    waiting = sorted(
        (tid for tid, t in done.items() if tid in _TUTORIALS and t.get("starAt") and not t.get("claimedBy")),
        key=order.index,
    )
    left = 0
    if waiting and await key_accounts.has_no_wallet(address):
        given = sum(1 for tid, t in done.items() if tid in _TUTORIALS and t.get("claimedBy"))
        room = max(0, key_accounts.QUEST_STARS_WITHOUT_WALLET - given)
        waiting, left = waiting[:room], len(waiting) - min(room, len(waiting))
    now = _now()
    for tid in waiting:
        _, tutorial, _ = _TUTORIALS[tid]
        await sky.record(address, star_story_id(tid), tutorial["starTitle"], STORY_GENRES, {character_id: "success"}, now)
    if waiting:
        await db.tutorial_progress.update_one(
            {"_id": address},
            {"$set": {
                **{f"tutorials.{tid}.claimedBy": character_id for tid in waiting},
                **{f"tutorials.{tid}.claimedAt": now for tid in waiting},
            }},
        )
    return {"claimed": waiting, "left": left, "characterId": character_id,
            "progress": _public(await db.tutorial_progress.find_one({"_id": address}))}
