"""
Raising a live story's price (POST /me/twine-live/{id}/access,
upgrade_live_access, 2026-12-27): its author only, one step at a time - free
to trial, trial to paid, never back. The story stays the one place for it: the
`$meta_access` line in StoryInit is rewritten in the live story, and its
metadata and shelf entry follow. Runs against the real database configured via
MONGODB_URI with a made-up live story that is removed again.
"""

import secrets

import pytest
from fastapi import HTTPException

from backend.db import get_database
from backend.routes.reviews import AccessUpgrade, _shelf_entry, upgrade_live_access
from backend.twine_graph import _extract_set_value, replace_set_value

AUTHOR = "5TestAccessUpgradeAuthor"
SOMEONE = "5TestAccessUpgradeSomeone"

_INIT = (
    '<<set $meta_title to "Bell">>\n'
    "<<set $meta_access to 'free'>>\n"
    '<<set $gold to 5>>'
)


def _scenes(init: str = _INIT, start: str = "Ring it [[End]]"):
    return [
        {"name": "StoryInit", "text": init, "tags": []},
        {"name": "Start", "text": start, "tags": []},
    ]


@pytest.fixture
async def live(mongodb_uri):
    db = get_database()
    story_id = f"test-access-{secrets.token_hex(6)}"
    doc = {
        "_id": story_id, "address": AUTHOR, "storyId": story_id, "name": "Bell",
        "metadata": {"meta_title": "Bell", "meta_access": "free"},
        "passages": _scenes(start="Ring it, pasted [[End]]"),
        "sourcePassages": _scenes(),
        "approvedAt": "2026-12-20T10:00:00+00:00",
    }
    await db.twine_live.insert_one(doc)
    await db.twine_shelf.insert_one(_shelf_entry(doc))
    yield story_id
    await db.twine_live.delete_one({"_id": story_id})
    await db.twine_shelf.delete_one({"_id": story_id})


async def _upgrade(story_id, to, address=AUTHOR):
    return await upgrade_live_access(story_id, AccessUpgrade(to=to), address=address)


def _init_text(passages):
    return next(p["text"] for p in passages if p["name"] == "StoryInit")


async def test_free_goes_to_trial_in_the_story_itself(live):
    db = get_database()

    assert await _upgrade(live, "trial") == {"ok": True, "storyId": live, "access": "trial"}

    story = await db.twine_live.find_one({"_id": live})
    # The line in StoryInit says it, as played and in the writer's own text;
    # nothing else of the story changes.
    for passages in (story["passages"], story["sourcePassages"]):
        assert _extract_set_value(_init_text(passages), "meta_access") == "trial"
        assert '<<set $meta_title to "Bell">>' in _init_text(passages)
        assert '<<set $gold to 5>>' in _init_text(passages)
    assert story["passages"][1]["text"] == "Ring it, pasted [[End]]"
    assert story["sourcePassages"][1]["text"] == "Ring it [[End]]"
    # Its metadata and the shelf follow from the line.
    assert story["metadata"] == {"meta_title": "Bell", "meta_access": "trial"}
    shelf = await db.twine_shelf.find_one({"_id": live})
    assert shelf["metadata"]["meta_access"] == "trial"
    [change] = story["accessChanges"]
    assert (change["by"], change["from"], change["to"]) == (AUTHOR, "free", "trial")
    assert change["at"].endswith("+00:00")


async def test_then_trial_goes_to_paid_and_no_further(live):
    await _upgrade(live, "trial")
    assert (await _upgrade(live, "paid"))["access"] == "paid"

    for to in ("paid", "trial", "free"):
        with pytest.raises(HTTPException) as refused:
            await _upgrade(live, to)
        assert refused.value.status_code == 409
    story = await get_database().twine_live.find_one({"_id": live})
    assert [c["to"] for c in story["accessChanges"]] == ["trial", "paid"]


async def test_one_step_at_a_time_and_a_second_click_changes_nothing(live):
    with pytest.raises(HTTPException) as skipped:
        await _upgrade(live, "paid")
    assert skipped.value.status_code == 409

    await _upgrade(live, "trial")
    with pytest.raises(HTTPException) as again:
        await _upgrade(live, "trial")
    assert again.value.status_code == 409
    story = await get_database().twine_live.find_one({"_id": live})
    assert story["metadata"]["meta_access"] == "trial" and len(story["accessChanges"]) == 1


async def test_only_its_author_raises_it(live):
    with pytest.raises(HTTPException) as refused:
        await _upgrade(live, "trial", address=SOMEONE)
    assert refused.value.status_code == 403
    assert (await get_database().twine_live.find_one({"_id": live}))["metadata"]["meta_access"] == "free"


async def test_a_story_that_isnt_live_has_no_price_to_raise(mongodb_uri):
    with pytest.raises(HTTPException) as refused:
        await _upgrade("test-access-not-live", "trial")
    assert refused.value.status_code == 404


async def test_a_story_kept_without_its_own_text_changes_as_played(live):
    db = get_database()
    await db.twine_live.update_one({"_id": live}, {"$set": {"sourcePassages": None}})

    await _upgrade(live, "trial")

    story = await db.twine_live.find_one({"_id": live})
    assert _extract_set_value(_init_text(story["passages"]), "meta_access") == "trial"
    assert story["sourcePassages"] is None


def test_the_line_is_rewritten_where_it_is_read():
    assert replace_set_value("<<set $meta_access = 'free'>>", "meta_access", "trial") == '<<set $meta_access = "trial">>'
    # Only the first, the one the check reads; another variable's line stays.
    text = '<<set $meta_access to "free">><<set $meta_access to "free">><<set $meta_accessible to 1>>'
    assert replace_set_value(text, "meta_access", "paid") == (
        '<<set $meta_access to "paid">><<set $meta_access to "free">><<set $meta_accessible to 1>>'
    )
    assert replace_set_value("<<set $gold to 5>>", "meta_access", "trial") is None
