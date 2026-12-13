"""
What each hero did with each story: one small document per hero and story
(collection `story_history`), so a hero's doc - read and written on nearly
every action, billed by its whole size - doesn't grow with every story the
hero plays.

    {_id: "address:characterId:storyId", address, characterId, storyId,
     finishedAt,   # the end of the last finished run, success or failure:
                   # the story counts as done (follow-up stories, to come)
     ending,       # how that run ended: {ending: success|failure, ran, died, at}
     freeLegend,   # {start, end}: a free story's run Legend, once per hero
     firstRun,     # the session of the hero's first run of it that ended (stood
                   # or ran): the one that counts the story in the hero's
                   # stats.adventureStories (counts_as_new_story)
     test}         # true for the admins' test and try runs ("test-..." ids)

Every field but the keys may be missing. Written by adventures (a run's end,
the free story marks) and the test and try runs; deleted with its hero
(players.delete_character), with a key account (key_accounts) and, for test
runs, by sky.forget_test_runs.
"""

from typing import Optional

from pymongo.errors import DuplicateKeyError


def _key(address: str, character_id: str, story_id: str) -> str:
    return f"{address}:{character_id}:{story_id}"


def _keys(address: str, character_id: str, story_id: str) -> dict:
    return {"address": address, "characterId": character_id, "storyId": story_id}


async def record_ending(
    db, address: str, character_id: str, story_id: str,
    finished_at: Optional[str], ending: Optional[dict], *, test: bool = False,
) -> None:
    """A finished run: the story is done for the hero, and `ending` is how it
    ended (None, when it can't be told, keeps the one before). The same call
    again writes the same values, so a retried or recovered ending is harmless."""
    fields = {**_keys(address, character_id, story_id), "finishedAt": finished_at}
    if ending is not None:
        fields["ending"] = ending
    if test:
        fields["test"] = True
    await db.story_history.update_one(
        {"_id": _key(address, character_id, story_id)}, {"$set": fields}, upsert=True
    )


async def mark_free_legend(db, address: str, character_id: str, story_id: str, moment: str, at: str) -> bool:
    """Marks a free story's run Legend for `moment` ("start" or "end") as given
    to the hero. True only for the call whose write set the mark - an update's
    modified count, which Firestore reports reliably (docs/DEVELOPERS.md) - so two
    requests at once never both give it."""
    key = _key(address, character_id, story_id)
    try:
        await db.story_history.update_one(
            {"_id": key}, {"$setOnInsert": _keys(address, character_id, story_id)}, upsert=True
        )
    except DuplicateKeyError:
        pass  # made by a request alongside this one
    marked = await db.story_history.update_one(
        {"_id": key, f"freeLegend.{moment}": {"$exists": False}},
        {"$set": {f"freeLegend.{moment}": at}},
    )
    return marked.modified_count == 1


async def counts_as_new_story(db, address: str, character_id: str, story_id: str, session_id: str) -> bool:
    """Whether this run (`session_id`) is the hero's first of the story to
    end, stood or ran: the first such run marks the hero's doc, and the answer
    stays true for that run on every retry, so a release cut off after the
    mark still counts the story once (adventures._release_character adds it to
    the hero's stats.adventureStories in its one conditional write)."""
    key = _key(address, character_id, story_id)
    try:
        await db.story_history.update_one(
            {"_id": key}, {"$setOnInsert": _keys(address, character_id, story_id)}, upsert=True
        )
    except DuplicateKeyError:
        pass  # made by a request alongside this one
    await db.story_history.update_one(
        {"_id": key, "firstRun": {"$exists": False}}, {"$set": {"firstRun": session_id}}
    )
    doc = await db.story_history.find_one({"_id": key}, {"firstRun": 1})
    return doc is not None and doc.get("firstRun") == session_id


async def forget_character(db, address: str, character_id: str) -> None:
    """Everything a hero did with stories goes with the hero."""
    await db.story_history.delete_many({"address": address, "characterId": character_id})


async def forget_tests(db, address: str) -> None:
    """The endings of a player's test and try runs."""
    await db.story_history.delete_many({"address": address, "test": True})
