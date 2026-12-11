"""The tutorials (backend/tutorials.py, data/tutorials.json).

- Steps are earned in order, tutorials of a set too; a step further on is
  refused and stores nothing.
- A finished step can be checked again: it reports, never earns twice.
- Reset starts an unfinished quest over (steps, remembered story, ids); a
  finished one is refused.
- Each check reads what its step teaches (The Editor: a story with a name
  of its own - any one, not tied to the first, so a deleted story never
  blocks the quest - opened (the editor's check from inside it), a scene
  called Start, Start linking on; Export & Import: the
  secret id before, after importing over it, after deleting and importing;
  Finding Help: the AI's scene, Helper, holds a link or command and the
  story check finds nothing in it, its findings handed back word for word;
  then the same story imported over itself with 5 more accepted scenes,
  the whole story linked from Start;
  Scene Window: Start links to Cave with text, Signpost holds the five
  link forms, Cave tagged in a colour
  other than Twine's own, set to Small, renamed to Dark Cave with Start's
  link following; Choices: Dark Cave leads to 3 scenes, every text once,
  a button or link that sets a value; Playtesting: a value set in
  one scene is shown or tested in another, the rest told; The Story Map:
  Start, Dark Cave and Tunnel in a row, the start moved to Dark Cave, Ledge
  deleted with no link left to it and the start back at Start; Merging: a
  fresh story, Start's three choices meeting again in one scene, which asks
  with an <<if>> for a value set on the way; Pictures: the Images list holds
  a picture, Start shows one from it and its card is Tall or Large, a
  picture as a link to a scene with text, the cover alone in StoryInit;
  Click a Picture: areas on Gate's picture to scenes with text, inside the
  picture, two apart; The Story Tab: a stylesheet with a colour or font, two
  pictures in a styled element, no broken link, no Story JavaScript; Text and
  Width: a font size, the inset set to 0, an inset of one's own on a class a
  scene uses, a first letter or similar on it; Both Ways: two of Start's
  choices both lead to the same two scenes, which ask for a value set on the
  way).
- The quests go in order across the sets: Quest 9 waits for Quest 8.
- The tag colour Twine gives a new tag is computed as the editor does.
- The last step records the tutorial's star in the player's sky, in Uncharted,
  with the tutorial's star title.
- The editor's Tutorial check with a step answers with that step's check.
- Claiming gives every waiting quest star to one living hero at once: a success
  of theirs in the sky; later quests' stars go to whoever claims next.
- The editor's default story names are those of every language it speaks.

These tests use the real database (MONGODB_URI).
"""

import json
import re
from pathlib import Path

import pytest

from backend import tutorials
from backend.routes.tutorials import TutorialStepRequest, check_twine_story
from backend.db import get_database

PLAYER = "5TestTutorialsPlayer"
T1, T2, T3, T4, T5, T6, T7, T8, T9, T10, T11, T12, T13, T14, T15, T16, T17, T18 = (
    "getting-around", "imports", "help", "scene-window", "choices", "testing", "story-map", "merging", "pictures",
    "hotspots", "story-tab", "text-width", "both-ways", "loops", "dice", "choice-lists", "new-version", "real-story")
T19, T20, T21, T22, T23 = "endings", "test-party", "write-once", "full-check", "key-to-wallet"
STORYTELLER = (T9, T10, T11, T12, T13, T14, T15, T16, T17)
EASY_PEASY = (T1, T2, T3, T4, T5, T6, T7, T8)
LOCALES = Path(__file__).parent.parent / "twinejs-integrated" / "public" / "locales"


async def _purge(db):
    await db.characters.delete_many({"address": PLAYER})
    await db.twine_stories.delete_many({"address": PLAYER})
    await db.tutorial_progress.delete_many({"_id": PLAYER})
    await db.player_skies.delete_many({"_id": PLAYER})
    await db.player_gifts.delete_many({"address": PLAYER})
    await db.key_accounts.delete_many({"_id": PLAYER})


@pytest.fixture
async def db(mongodb_uri):
    database = get_database()
    await _purge(database)
    try:
        yield database
    finally:
        await _purge(database)


async def _story(db, story_id, name, passages=None, ifid="IFID-1", when="2026-12-07T10:00:00Z"):
    await db.twine_stories.update_one(
        {"address": PLAYER, "storyId": story_id},
        {"$set": {"address": PLAYER, "storyId": story_id, "name": name, "ifid": ifid, "lastUpdate": when,
                  "storyData": {}, "passages": passages or [{"name": "Untitled Passage", "text": ""}]}},
        upsert=True,
    )


async def _earn(*steps, tutorial=T1, story_id=None):
    for step in steps:
        result = await tutorials.attempt(PLAYER, tutorial, step, story_id)
        assert result["credited"], result


async def _getting_around_done(db):
    await _story(db, "s1", "Dark Cave", [{"name": "Start", "text": "Go [[Next]]"}, {"name": "Next", "text": ""}])
    await _earn("twine", "login", "first-story")
    await _earn("open-story", "rename-scene", "add-scene", story_id="s1")


def test_the_default_story_names_are_the_editors():
    if not LOCALES.is_dir():
        pytest.skip("the editor's submodule isn't checked out")
    names = {json.loads(f.read_text())["store"]["storyDefaults"]["name"] for f in LOCALES.glob("*.json")}
    assert names == set(tutorials.DEFAULT_STORY_NAMES)


async def test_steps_go_in_order(db):
    result = await tutorials.attempt(PLAYER, T1, "login")

    assert not result["credited"] and not result["passed"]
    assert "Twine" in result["problems"][0]
    assert await db.tutorial_progress.find_one({"_id": PLAYER}) is None


async def test_a_done_step_reports_but_never_earns_again(db):
    await _earn("twine")

    again = await tutorials.attempt(PLAYER, T1, "twine")

    assert again["passed"] and again["done"] and not again["credited"]


async def test_a_new_story_needs_a_name_of_its_own(db):
    await _earn("twine", "login")
    await _story(db, "s1", "Untitled Story 2")

    refused = await tutorials.attempt(PLAYER, T1, "first-story")
    assert not refused["passed"] and "No story" in refused["problems"][0]
    from_editor = await tutorials.attempt(PLAYER, T1, "first-story", "s1")
    assert not from_editor["passed"] and "Untitled Story 2" in from_editor["problems"][0]

    await _story(db, "s1", "Dark Cave")
    result = await tutorials.attempt(PLAYER, T1, "first-story")
    assert result["credited"] and result["story"]["storyId"] == "s1"
    doc = await db.tutorial_progress.find_one({"_id": PLAYER})
    assert doc["tutorials"][T1]["story"] == "s1"


async def test_the_scene_steps_read_any_story_with_a_name_of_its_own(db):
    await _story(db, "s1", "Dark Cave")
    await _earn("twine", "login", "first-story")
    await _story(db, "other", "Another Tale", when="2026-12-07T11:00:00Z")
    await _story(db, "plain", "Untitled Story 3")

    # Opened: only the editor's check from inside a story - any one with a name of its own.
    assert "Double-click" in (await tutorials.attempt(PLAYER, T1, "open-story"))["problems"][0]
    assert "still called" in (await tutorials.attempt(PLAYER, T1, "open-story", "plain"))["problems"][0]
    await _earn("open-story", story_id="other")
    doc = await db.tutorial_progress.find_one({"_id": PLAYER})
    assert doc["tutorials"][T1]["story"] == "other"

    # Without a story from the editor, a step reads the one the quest worked on last.
    assert "No scene is called Start" in (await tutorials.attempt(PLAYER, T1, "rename-scene"))["problems"][0]

    await _story(db, "s1", "Dark Cave", [{"name": "Start", "text": "Nothing yet"}])
    await _earn("rename-scene", story_id="s1")
    assert "doesn't lead anywhere" in (await tutorials.attempt(PLAYER, T1, "add-scene"))["problems"][0]

    await _story(db, "s1", "Dark Cave", [{"name": "Start", "text": "Go [[Next]]"}, {"name": "Next", "text": ""}])
    await _earn("add-scene", story_id="s1")


async def test_a_story_gone_from_the_library_never_blocks_the_quest(db):
    await _story(db, "s1", "Dark Cave")
    await _earn("twine", "login", "first-story")
    await db.twine_stories.delete_one({"address": PLAYER, "storyId": "s1"})

    # The story the quest remembered is gone: the player opens another one and goes on.
    await _story(db, "s2", "Checky")
    await _earn("open-story", story_id="s2")


async def test_the_last_step_earns_the_star_but_the_sky_gets_it_only_when_a_hero_claims_it(db):
    await _hero(db, "hero-a")
    await _getting_around_done(db)

    doc = await db.tutorial_progress.find_one({"_id": PLAYER})
    assert doc["tutorials"][T1]["finishedAt"] and doc["tutorials"][T1]["starAt"]
    progress = await tutorials.progress(PLAYER)
    assert progress["tutorials"][T1]["star"] is True
    # Waiting: off the star maps, so it lights no figure and no grey set can take it.
    sky_doc = await db.player_skies.find_one({"_id": PLAYER}) or {}
    assert tutorials.star_story_id(T1) not in (sky_doc.get("stories") or {})

    await tutorials.claim_open_stars(PLAYER, "hero-a")

    star = (await db.player_skies.find_one({"_id": PLAYER}))["stories"][tutorials.star_story_id(T1)]
    assert star["title"] == "Found the Way In"
    assert star["region"] == "Uncharted"
    assert star["heroes"]["hero-a"]["result"] == "success"


async def test_a_quest_star_placed_before_claiming_existed_is_removed_once(db):
    import scripts.remove_unclaimed_quest_stars as migration

    story = {"title": "Found the Way In", "region": "Uncharted", "opening": 0, "figure": 0, "star": 0,
             "last": {"at": "2026-12-09T00:00:00+00:00", "heroes": {}}, "heroes": {}}
    claimed = {**story, "star": 1, "heroes": {"hero-a": {"result": "success", "at": "2026-12-09T00:00:00+00:00"}}}
    await db.player_skies.update_one({"_id": PLAYER}, {"$set": {"stories": {
        tutorials.star_story_id(T1): story, tutorials.star_story_id(T2): claimed,
    }}}, upsert=True)

    assert await migration.remove_for(PLAYER) == [tutorials.star_story_id(T1)]
    stories = (await db.player_skies.find_one({"_id": PLAYER}))["stories"]
    assert list(stories) == [tutorials.star_story_id(T2)]  # a claimed one stays
    assert await migration.remove_for(PLAYER) == []  # safe to run again


async def test_tutorials_go_in_order(db):
    await _story(db, "s1", "Dark Cave")

    result = await tutorials.attempt(PLAYER, T2, "export", "s1")

    assert not result["credited"] and "The Editor" in result["problems"][0]


async def test_export_and_import_show_the_secret_id(db):
    await _getting_around_done(db)

    await _earn("export", tutorial=T2, story_id="s1")
    # Imported over the same name: same secret id.
    await _story(db, "s2", "Dark Cave")
    wrong = await tutorials.attempt(PLAYER, T2, "import-over", "s2")
    assert "different secret id" in wrong["problems"][0]
    await db.twine_stories.delete_one({"address": PLAYER, "storyId": "s2"})
    await _earn("import-over", tutorial=T2, story_id="s1")

    # Deleted, then imported: same name, a new secret id.
    still = await tutorials.attempt(PLAYER, T2, "delete-import", "s1")
    assert "same secret id" in still["problems"][0]
    await _story(db, "s3", "Dark Cave")
    old_left = await tutorials.attempt(PLAYER, T2, "delete-import", "s3")
    assert "still in your library" in old_left["problems"][0]
    await db.twine_stories.delete_one({"address": PLAYER, "storyId": "s1"})
    await _earn("delete-import", tutorial=T2, story_id="s3")

    state = (await tutorials.progress(PLAYER))["tutorials"][T2]
    assert state["seen"]["export"]["storyId"] == "s1"
    assert state["seen"]["delete-import"]["storyId"] == "s3"
    assert state["seen"]["export"]["ifid"] == state["seen"]["delete-import"]["ifid"]
    assert state["finishedAt"] and state["star"]


async def test_reset_starts_an_unfinished_quest_over(db):
    await _getting_around_done(db)
    await _earn("export", tutorial=T2, story_id="s1")
    # The exported story is lost (imported as a copy, the original deleted): a dead end.
    await db.twine_stories.delete_one({"address": PLAYER, "storyId": "s1"})
    await _story(db, "s2", "Dark Cave")
    stuck = await tutorials.attempt(PLAYER, T2, "import-over", "s2")
    assert "different secret id" in stuck["problems"][0]

    progress = await tutorials.reset(PLAYER, T2)

    state = progress["tutorials"][T2]
    assert state["steps"] == {} and state["seen"] == {}
    doc = await db.tutorial_progress.find_one({"_id": PLAYER})
    assert "story" not in doc["tutorials"][T2]
    # The other quest is untouched.
    assert progress["tutorials"][T1]["finishedAt"]
    # The lesson runs again with the story now in the library.
    await _earn("export", tutorial=T2, story_id="s2")
    await _earn("import-over", tutorial=T2, story_id="s2")
    seen = (await tutorials.progress(PLAYER))["tutorials"][T2]["seen"]
    assert seen["export"]["storyId"] == "s2"


async def test_a_finished_quest_cannot_be_reset(db):
    await _getting_around_done(db)
    await _finish_imports(db)

    with pytest.raises(tutorials.TutorialFinished):
        await tutorials.reset(PLAYER, T2)
    state = (await tutorials.progress(PLAYER))["tutorials"][T2]
    assert len(state["steps"]) == 3 and state["seen"]["export"]["storyId"] == "s1"


async def test_reset_with_nothing_done_is_harmless(db):
    progress = await tutorials.reset(PLAYER, T2)

    assert progress == {"tutorials": {}}
    with pytest.raises(tutorials.UnknownTutorial):
        await tutorials.reset(PLAYER, "no-such-quest")


async def test_the_editors_check_with_a_step_runs_that_step(db):
    await _story(db, "s1", "Dark Cave")
    await _earn("twine", "login")

    answer = await check_twine_story("s1", TutorialStepRequest(tutorial=T1, step="first-story"), address=PLAYER)

    assert answer["ok"] is True and answer["errors"] == []
    assert answer["tutorial"]["credited"] and answer["tutorial"]["story"]["name"] == "Dark Cave"


async def test_an_unknown_step_is_not_found(db):
    with pytest.raises(tutorials.UnknownTutorial):
        await tutorials.attempt(PLAYER, T1, "no-such-step")


async def _hero(db, hero_id, alive=True):
    # One soul slot per hero (a unique index), so each its own.
    slot = await db.characters.count_documents({"address": PLAYER}) + 1
    await db.characters.insert_one({"address": PLAYER, "id": hero_id, "slotNumber": slot,
                                    "vitalStatus": ["alive" if alive else "dead"]})


async def _finish_imports(db):
    await _earn("export", tutorial=T2, story_id="s1")
    await _earn("import-over", tutorial=T2, story_id="s1")
    await db.twine_stories.delete_one({"address": PLAYER, "storyId": "s1"})
    await _story(db, "s3", "Dark Cave")
    await _earn("delete-import", tutorial=T2, story_id="s3")


async def test_claiming_gives_all_waiting_stars_to_one_hero(db):
    await _hero(db, "hero-a")
    await _hero(db, "hero-b")
    await _getting_around_done(db)

    first = await tutorials.claim_open_stars(PLAYER, "hero-a")

    assert first["claimed"] == [T1]
    assert first["progress"]["tutorials"][T1]["claimedBy"] == "hero-a"
    star = (await db.player_skies.find_one({"_id": PLAYER}))["stories"][tutorials.star_story_id(T1)]
    assert star["heroes"]["hero-a"]["result"] == "success"
    # Nothing waits any more.
    assert (await tutorials.claim_open_stars(PLAYER, "hero-b"))["claimed"] == []

    # A later quest's star goes to whoever claims next.
    await _finish_imports(db)
    second = await tutorials.claim_open_stars(PLAYER, "hero-b")
    assert second["claimed"] == [T2]
    assert second["progress"]["tutorials"][T1]["claimedBy"] == "hero-a"


async def test_only_a_living_hero_of_the_player_claims(db):
    await _hero(db, "fallen", alive=False)
    await _getting_around_done(db)

    with pytest.raises(tutorials.HeroCannotClaim):
        await tutorials.claim_open_stars(PLAYER, "fallen")
    with pytest.raises(tutorials.HeroCannotClaim):
        await tutorials.claim_open_stars(PLAYER, "someone-elses")
    assert (await tutorials.progress(PLAYER))["tutorials"][T1]["claimedBy"] is None


async def test_the_help_quest_takes_an_ai_scene_the_story_check_accepts(db):
    await _getting_around_done(db)
    await _finish_imports(db)
    await _earn("twine-help", "sugarcube-docs", "people", tutorial=T3)

    async def helper(text):
        await _story(db, "s3", "Dark Cave", [{"name": "Start", "text": "[[Next]]"}, {"name": "Next", "text": "Onward."},
                                             {"name": "Helper", "text": text}])
        return await tutorials.attempt(PLAYER, T3, "ask-ai", "s3")

    await _story(db, "s3", "Dark Cave", [{"name": "Start", "text": "[[Next]]"}])
    assert "No scene is called Helper" in (await tutorials.attempt(PLAYER, T3, "ask-ai", "s3"))["problems"][0]
    assert "leave it out" in (await helper(":: Ferry\nThe ferryman waits. [[Pay|Boat]]"))["problems"][0]
    assert "no link or command" in (await helper("The ferryman waits."))["problems"][0]

    # What the check finds comes back word for word, to hand back to the AI.
    refused = await helper('<<script>>alert(1)<</script>> <<textbox "$coin" "">> [[Pay|Boat]]')
    assert not refused["credited"]
    assert "Paste these lines back into the AI chat" in refused["problems"][0]
    assert any("<<script>>" in line for line in refused["problems"][1:])
    assert any("<<textbox>>" in line for line in refused["problems"][1:])
    # Even a note keeps the step open: the AI should write only accepted forms.
    assert not (await helper("@@color:red;Pay up@@ [[Pay|Boat]]"))["credited"]

    many = await helper("\n".join(f"<<run x{i}>>" for i in range(9)))
    assert many["problems"][-1] == f"... and {9 - tutorials.SCENE_FINDINGS_SHOWN} more"

    done = await helper('The ferryman holds out his hand.\n'
                        '<<if $lead.equipment.includes("rope")>>He eyes your rope.<</if>>\n'
                        '<<button [[Pay a coin|Boat]]>><<set $coins -= 1>><</button>>\n[[Swim|River]]')
    assert done["credited"] and not done["finished"], done

    # Many scenes at once: five of the AI's scenes imported over the same story, all linked from Start.
    base = [{"name": "Start", "text": "[[Next]] [[Ask the helper|Helper]] [[Go to the river|Ferry]]"},
            {"name": "Next", "text": "Onward."},
            {"name": "Helper", "text": "[[Pay a coin|Boat]] [[Swim|River]]"}]

    async def imported(*scenes, story_id="s3", start=base):
        await _story(db, story_id, "Dark Cave", [*start, *scenes])
        return await tutorials.attempt(PLAYER, T3, "import-scenes", story_id)

    ferry = {"name": "Ferry", "text": "The ferryman waits. [[Pay a coin|Boat]] [[Swim|River]]"}
    boat = {"name": "Boat", "text": "The ferry rocks. [[Land|Shore]]"}
    river = {"name": "River", "text": "<<set $courage to 1>>Cold water. [[Climb out|Shore]]"}
    shore = {"name": "Shore", "text": "Dry land at last. [[Walk on|Village]]"}
    village = {"name": "Village", "text": '<<set $isEnding to "success">>You made it.'}
    five = [ferry, boat, river, shore, village]

    some = await imported(ferry, boat, {"name": "River", "text": ""})
    assert some["problems"][0].startswith("2 new scenes with text so far")
    other = await imported(*five, story_id="s4")
    assert "different secret id" in other["problems"][0]
    twice = await imported(*five, {"name": "Start", "text": "Again [[Boat]]"})
    assert "Two scenes are called Start" in twice["problems"][0]
    bad = await imported(ferry, boat, {"name": "River", "text": "<<run swim()>> [[Climb out|Shore]]"}, shore, village)
    assert "Paste these lines back into the AI chat" in bad["problems"][0]
    assert any("<<run>>" in line for line in bad["problems"][1:])
    back = await imported(ferry, boat, river, shore, {"name": "Village", "text": "[[Again|Start]]"})
    assert "Village leads back to Start" in back["problems"][0]
    lost = await imported(ferry, boat, river, {"name": "Shore", "text": "[[Walk on|Town]]"}, village)
    assert '"Town"' in lost["problems"][0]
    alone = await imported(*five, start=[{"name": "Start", "text": "[[Next]] [[Go to the river|Ferry]]"}, *base[1:]])
    assert alone["problems"][0].startswith("Helper isn't linked into the story")

    finished = await imported(*five)
    assert finished["credited"] and finished["finished"] and finished["star"], finished


async def _quests_done(db, *tutorial_ids, story="s1"):
    """Earlier quests finished, as the progress records them (their steps aren't needed)."""
    await db.tutorial_progress.update_one(
        {"_id": PLAYER},
        {"$set": {"address": PLAYER, **{f"tutorials.{t}.finishedAt": "2026-12-10T10:00:00Z" for t in tutorial_ids},
                  f"tutorials.{tutorial_ids[-1]}.story": story}},
        upsert=True,
    )


async def test_the_scene_window_quest_reads_text_tag_size_and_rename(db):
    await _quests_done(db, T1, T2, T3)
    start = {"name": "Start", "text": "[[Next]] [[Enter the cave|Cave]]"}

    async def check(step, *scenes, tag_colours=None):
        await _story(db, "s1", "Dark Cave", list(scenes))
        if tag_colours is not None:
            await db.twine_stories.update_one({"address": PLAYER, "storyId": "s1"},
                                              {"$set": {"storyData.tagColors": tag_colours}})
        return await tutorials.attempt(PLAYER, T4, step, "s1")

    no_link = await check("write-link", {"name": "Start", "text": "[[Next]]"})
    assert "doesn't link to Cave" in no_link["problems"][0]
    empty = await check("write-link", start, {"name": "Cave", "text": ""})
    assert "still empty" in empty["problems"][0]
    cave = {"name": "Cave", "text": "It is cold.", "width": 100, "height": 200}
    assert (await check("write-link", start, cave))["credited"]

    signpost = lambda text: {"name": "Signpost", "text": text}  # noqa: E731
    some = await check("link-forms", start, cave, signpost("[[Cave]]\n[[Enter the cave|Cave]]"))
    assert some["problems"][0].startswith("Signpost still needs 3 of the five forms")
    five = "\n".join(tutorials.LINK_FORMS.values())
    back = await check("link-forms", start, cave, signpost(five + "\n[[Home|Start]]"))
    assert back["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    lost = await check("link-forms", start, cave, signpost(five.replace("->Next", "->Road")))
    assert '"Road"' in lost["problems"][0]
    twice = await check("link-forms", start, cave, {"name": "Next", "text": ""}, signpost(five + "\n[[Cave]]"))
    assert "twice" in twice["problems"][0]
    assert (await check("link-forms", start, cave, {"name": "Next", "text": ""}, signpost(five)))["credited"]

    assert "no tag yet" in (await check("tag", start, cave))["problems"][0]
    tagged = {**cave, "tags": ["dark"]}
    # Twine gives "dark" yellow: still its own colour.
    own = await check("tag", start, tagged, tag_colours={"dark": "yellow"})
    assert "still has the colour Twine gave it (yellow)" in own["problems"][0]
    assert not (await check("tag", start, tagged, tag_colours={"dark": "none"}))["credited"]
    assert (await check("tag", start, tagged, tag_colours={"dark": "purple"}))["credited"]

    tall = await check("size", start, tagged)
    assert tall["problems"] == ["Cave is Tall. Open it, click Size and choose Small."]
    small = {**tagged, "height": 100}
    assert (await check("size", start, small))["credited"]

    assert "click Rename" in (await check("rename", start, small))["problems"][0]
    renamed = {**small, "name": "Dark Cave"}
    both = await check("rename", start, small, renamed)
    assert "still a scene called Cave" in both["problems"][0]
    lost = await check("rename", {"name": "Start", "text": "[[Next]]"}, renamed)
    assert "doesn't link to Dark Cave" in lost["problems"][0]
    done = await check("rename", {"name": "Start", "text": "[[Next]] [[Enter the cave|Dark Cave]]"}, renamed)
    assert done["credited"] and done["finished"] and done["star"], done


def test_twines_tag_colours_are_the_editors():
    """tutorials.TWINE_TAG_HUES are color.ts colorString's thresholds, in order, and the hue
    is hueString's sum of character codes mod 360."""
    source = (Path(__file__).parent.parent / "twinejs-integrated" / "src" / "util" / "color.ts").read_text()
    body = source[source.index("export function colorString"):]
    thresholds = tuple((int(n), c) for n, c in re.findall(r"if \(hue < (\d+)\) \{\s*return '(\w+)';", body))
    assert thresholds == tutorials.TWINE_TAG_HUES
    assert re.search(r"return '(\w+)';\s*\}\s*$", body.strip()).group(1) == "red"
    assert "result += value.charCodeAt(i)" in source and "return result % 360" in source
    assert [tutorials.twine_tag_colour(t) for t in ("dark", "x", "danger", "dungeon")] == ["yellow", "green", "blue", "orange"]


async def test_the_choices_quest_reads_ways_texts_and_a_click_that_sets(db):
    await _quests_done(db, T1, T2, T3, T4)
    others = [{"name": n, "text": "Here."} for n in ("Start", "Signpost", "Tunnel", "Ledge")]

    async def check(step, cave_text, *scenes):
        await _story(db, "s1", "Dark Cave", [{"name": "Dark Cave", "text": cave_text}, *(scenes or others)])
        return await tutorials.attempt(PLAYER, T5, step, "s1")

    two = await check("three-ways", "[[Go deeper|Tunnel]] [[Climb the ledge|Ledge]]")
    assert two["problems"][0].startswith("Dark Cave leads to 2 scenes so far")
    missing = await check("three-ways", "[[Go deeper|Tunnel]] [[Climb the ledge|Ledge]] [[Swim|Lake]]")
    assert '"Lake"' in missing["problems"][0]
    # A button's quoted destination counts as a way on.
    back = await check("three-ways", "[[Go deeper|Tunnel]] [[Climb the ledge|Ledge]] [[Turn back|Start]]")
    assert back["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    three = '[[Go deeper|Tunnel]] [[Climb the ledge|Ledge]] <<button "Turn back" "Signpost">><</button>>'
    assert (await check("three-ways", three))["credited"]

    twice = await check("texts-once", "[[Go deeper|Tunnel]] [[Go deeper|Ledge]] [[Turn back|Signpost]]")
    assert "twice" in twice["problems"][0] and not twice["credited"]
    assert (await check("texts-once", three))["credited"]

    plain = await check("button-sets", three)
    assert "no button that sets a value" in plain["problems"][0]
    refused = await check("button-sets", three + " <<button [[Take it|Tunnel]]>><<run x()>><</button>>")
    assert not refused["credited"]
    button = "<<button [[Take the torch|Tunnel]]>><<set $torch to true>><</button>> [[Climb the ledge|Ledge]] [[Turn back|Signpost]]"
    done = await check("button-sets", button)
    assert done["credited"] and done["finished"] and done["star"], done


async def test_a_link_setter_counts_as_a_click_that_sets(db):
    await _quests_done(db, T1, T2, T3, T4)
    await db.tutorial_progress.update_one({"_id": PLAYER}, {"$set": {
        f"tutorials.{T5}.steps.three-ways": "2026-12-10T10:00:00Z", f"tutorials.{T5}.steps.texts-once": "2026-12-10T10:00:00Z"}})
    await _story(db, "s1", "Dark Cave", [{"name": "Dark Cave", "text": "[[Take the torch|Tunnel][$torch to true]] [[Back|Signpost]]"}])

    assert (await tutorials.attempt(PLAYER, T5, "button-sets", "s1"))["credited"]


async def test_the_testing_quest_wants_a_value_set_in_one_scene_and_shown_in_another(db):
    await _quests_done(db, T1, T2, T3, T4, T5)
    await _earn("test-play", tutorial=T6)
    button = {"name": "Dark Cave", "text": "<<button [[Take the torch|Tunnel]]>><<set $torch to true>><</button>>"}

    async def check(*scenes):
        await _story(db, "s1", "Dark Cave", list(scenes))
        return await tutorials.attempt(PLAYER, T6, "show-value", "s1")

    assert "No scene sets a value" in (await check({"name": "Tunnel", "text": "Dark."}))["problems"][0]
    unread = await check(button, {"name": "Tunnel", "text": "Dark."})
    assert "$torch is set, but no other scene shows it" in unread["problems"][0]
    # Setting it again elsewhere doesn't show it; the Legend is the platform's.
    reset = await check(button, {"name": "Tunnel", "text": "<<set $torch to false>> <<if $lead.mercy gt 1>>x<</if>>"})
    assert not reset["credited"]
    refused = await check(button, {"name": "Tunnel", "text": "<<if $torch = true>>Light.<</if>>"})
    assert not refused["credited"] and "= only sets a value" in refused["problems"][0]
    done = await check(button, {"name": "Tunnel", "text": "<<if $torch>>Your torch lights the walls.<<else>>It is pitch dark.<</if>>"})
    assert done["credited"], done

    await _earn("debug-bar", "phone", "proof", tutorial=T6)
    assert (await tutorials.progress(PLAYER))["tutorials"][T6]["finishedAt"]


async def test_the_story_map_quest_reads_a_row_the_start_and_a_delete(db):
    await _quests_done(db, T1, T2, T3, T4, T5, T6)

    def scene(name, left, top, text="Here.", width=100):
        return {"id": f"id-{name}", "name": name, "text": text, "left": left, "top": top, "width": width, "height": 100}

    async def check(step, *scenes, start="Start"):
        await _story(db, "s1", "Dark Cave", list(scenes))
        await db.twine_stories.update_one({"address": PLAYER, "storyId": "s1"},
                                          {"$set": {"storyData.startPassage": f"id-{start}"}})
        return await tutorials.attempt(PLAYER, T7, step, "s1")

    cave = "[[Go deeper|Tunnel]] [[Climb the ledge|Ledge]]"
    column = await check("row", scene("Start", 100, 100), scene("Dark Cave", 100, 250, cave), scene("Tunnel", 100, 400))
    assert "aren't in one row" in column["problems"][0]
    covered = await check("row", scene("Start", 100, 100), scene("Dark Cave", 150, 110, cave), scene("Tunnel", 300, 100))
    assert "Dark Cave should stand right of Start" in covered["problems"][0]
    row = [scene("Start", 100, 100), scene("Dark Cave", 250, 110, cave), scene("Tunnel", 400, 100), scene("Ledge", 250, 250)]
    assert (await check("row", *row))["credited"]
    await _earn("go-to-zoom", "undo", tutorial=T7)

    still = await check("start-here", *row)
    assert "still starts at Start" in still["problems"][0]
    assert (await check("start-here", *row, start="Dark Cave"))["credited"]

    there = await check("delete", *row, start="Dark Cave")
    assert "Ledge is still there" in there["problems"][0]
    broken = await check("delete", *row[:3], start="Dark Cave")
    assert "Dark Cave still leads to Ledge" in broken["problems"][0]
    fixed = [scene("Start", 100, 100), scene("Dark Cave", 250, 110, "[[Go deeper|Tunnel]]"), scene("Tunnel", 400, 100)]
    assert "begins at Start" in (await check("delete", *fixed, start="Dark Cave"))["problems"][0]
    done = await check("delete", *fixed)
    assert done["credited"] and done["finished"] and done["star"], done


def test_the_five_link_forms_are_told_apart():
    forms = {link: tutorials.link_form(*tutorials._LINK.search(link).groups())
             for link in tutorials.LINK_FORMS.values()}
    assert list(forms.values()) == list(tutorials.LINK_FORMS)
    # A scene name with a hyphen is still a plain link.
    assert tutorials.link_form("Half-way", None) == "plain"


def test_quest_titles_fit_one_line_of_the_panel():
    """'Quest N: title' fits one line of the panel beside the editor: titles of at most 15 characters."""
    titles = [t["title"] for a_set in json.loads((Path(tutorials.__file__).parent / "data" / "tutorials.json")
                                                  .read_text())["sets"] for t in a_set["tutorials"]]
    assert all(len(title) <= 15 for title in titles), [t for t in titles if len(t) > 15]


async def test_the_merging_quest_wants_ways_that_meet_again_and_remember(db):
    await _quests_done(db, T1, T2, T3, T4, T5, T6, T7)
    await _story(db, "s9", "The River", [{"name": "Start", "text": ""}], when="2026-12-10T12:00:00Z")
    await _earn("fresh-story", tutorial=T8)
    start = {"name": "Start", "text": "[[Take the bridge|Bridge]] [[Wade the river|River]] [[Take the ferry|Ferry]]"}

    def ways(camp="Camp", **sets):
        return [{"name": n, "text": f"{sets.get(n, '')}A line. [[Go on|{camp}]]"} for n in ("Bridge", "River", "Ferry")]

    async def check(step, *scenes):
        await _story(db, "s9", "The River", list(scenes), when="2026-12-10T12:00:00Z")
        return await tutorials.attempt(PLAYER, T8, step, "s9")

    two = await check("ways-meet", {"name": "Start", "text": "[[Take the bridge|Bridge]] [[Wade the river|River]]"})
    assert two["problems"][0].startswith("Start leads to 2 scenes so far")
    apart = ways()[:2] + [{"name": "Ferry", "text": "[[Go on|Inn]]"}]
    assert "don't meet again" in (await check("ways-meet", start, *apart, {"name": "Camp", "text": "x"}))["problems"][0]
    back = ways()[:2] + [{"name": "Ferry", "text": "[[Again|Start]] [[Go on|Camp]]"}]
    assert (await check("ways-meet", start, *back))["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    camp = {"name": "Camp", "text": "You make camp."}
    assert (await check("ways-meet", start, *ways(), camp))["credited"]

    forgot = await check("remember-way", start, *ways(), camp)
    assert "Nothing on the way remembers" in forgot["problems"][0]
    sets = {"Bridge": '<<set $way to "bridge">>', "River": '<<set $way to "river">>', "Ferry": '<<set $way to "ferry">>'}
    unasked = await check("remember-way", start, *ways(**sets), camp)
    assert "Camp doesn't ask yet" in unasked["problems"][0]
    asked = {"name": "Camp", "text": '<<if $way is "river">>Your boots are still wet.<<elseif $way is "ferry">>'
                                     'You paid the ferryman.<<else>>The bridge held.<</if>>'}
    assert (await check("remember-way", start, *ways(**sets), asked))["credited"]
    await _earn("watch-it", tutorial=T8)
    assert (await tutorials.progress(PLAYER))["tutorials"][T8]["finishedAt"]



@pytest.fixture
def images(monkeypatch):
    """The story's Images list, as twine_images.list_images would give it (no bucket in tests)."""
    files: set = set()

    def list_images(wallet, stage, story_id):
        assert (wallet, stage, story_id) == (PLAYER, "create", "s9")
        return [{"filename": f} for f in sorted(files)]

    monkeypatch.setattr(tutorials.twine_images, "list_images", list_images)
    return files


async def test_the_quests_go_in_order_across_the_sets(db, images):
    await _quests_done(db, *EASY_PEASY[:-1])
    refused = await tutorials.attempt(PLAYER, T9, "upload", "s9")
    assert refused["problems"] == ['Finish "Merging" first - the quests go in order.']


async def test_the_pictures_quest_reads_the_images_list_a_card_a_picture_link_and_the_cover(db, images):
    await _quests_done(db, *EASY_PEASY, story="s9")

    async def check(step, *scenes):
        await _story(db, "s9", "The River", list(scenes), when="2026-12-10T12:00:00Z")
        return await tutorials.attempt(PLAYER, T9, step, "s9")

    start = {"name": "Start", "text": "The river.", "width": 100, "height": 100}
    assert "Images list is still empty" in (await check("upload", start))["problems"][0]
    images.add("gate.webp")
    assert (await check("upload", start))["credited"]

    assert "shows no picture yet" in (await check("show-picture", start))["problems"][0]
    as_link = {**start, "text": "[img[gate.webp][Gate]] The river."}
    assert "as a link - that comes later" in (await check("show-picture", as_link))["problems"][0]
    missing = await check("show-picture", {**start, "text": "[img[river.webp]] The river."})
    assert missing["problems"][0].startswith("river.webp isn't in this story's Images list")
    outside = await check("show-picture", {**start, "text": "[img[https://example.com/a.webp]] The river."})
    assert "loads from outside the story" in outside["problems"][0]
    shown = {**start, "text": "[img[gate.webp]]\nThe river. [[Wade in|River]]"}
    assert (await check("show-picture", shown))["credited"]

    small = await check("card", shown)
    assert small["problems"][0].startswith("Start's card is Small")
    assert (await check("card", {**shown, "height": 200}))["credited"]

    tall = {**shown, "height": 200}
    assert "no picture as a link yet" in (await check("picture-link", tall))["problems"][0]
    linked = {**tall, "text": "[img[gate.webp][Gate]]\nThe river."}
    assert "no scene with that name" in (await check("picture-link", linked))["problems"][0]
    assert "Gate is still empty" in (await check("picture-link", linked, {"name": "Gate", "text": ""}))["problems"][0]
    to_start = {**tall, "text": "[img[gate.webp][Start]]"}
    assert (await check("picture-link", to_start))["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    gate = {"name": "Gate", "text": "The gate creaks."}
    assert (await check("picture-link", linked, gate))["credited"]

    assert "no StoryInit scene yet" in (await check("cover", linked, gate))["problems"][0]
    two = {"name": "StoryInit", "text": "[img[gate.webp]][img[cover.webp]]"}
    assert "one picture only" in (await check("cover", linked, gate, two))["problems"][0]
    a_link = {"name": "StoryInit", "text": "[img[gate.webp][Gate]]"}
    assert "not a link" in (await check("cover", linked, gate, a_link))["problems"][0]
    cover = {"name": "StoryInit", "text": "<<set $meta_title to 'The River'>>\n[img[cover.webp]]"}
    assert "cover.webp isn't in" in (await check("cover", linked, gate, cover))["problems"][0]
    images.add("cover.webp")
    done = await check("cover", linked, gate, cover)
    assert done["credited"] and done["finished"]


async def test_the_hotspot_quest_wants_areas_on_the_picture_and_apart(db, images):
    await _quests_done(db, *EASY_PEASY, T9, story="s9")
    images.add("gate.webp")
    yard, wall = {"name": "Courtyard", "text": "Cobbles."}, {"name": "Wall", "text": "Stones."}

    async def check(step, gate_text, *scenes):
        await _story(db, "s9", "The River", [{"name": "Gate", "text": gate_text}, yard, wall, *scenes],
                     when="2026-12-10T12:00:00Z")
        return await tutorials.attempt(PLAYER, T10, step, "s9")

    pic = "[img[gate.webp]]\nThe gate.\n"
    assert "no clickable area yet" in (await check("first-area", pic))["problems"][0]
    as_link = "[img[gate.webp][Wall]]\n<<area 0.10 0.20 0.30 0.40 [[Courtyard]]>>"
    assert "first picture is a link" in (await check("first-area", as_link))["problems"][0]
    past = await check("first-area", pic + "<<area 0.80 0.20 0.30 0.40 [[Courtyard]]>>")
    assert "reaches past the picture" in past["problems"][0]
    nowhere = await check("first-area", pic + "<<area 0.10 0.20 0.30 0.40 [[Untitled Passage]]>>")
    assert "no scene with that name" in nowhere["problems"][0]
    home = await check("first-area", pic + "<<area 0.10 0.20 0.30 0.40 [[Start]]>>", {"name": "Start", "text": "x"})
    assert home["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    one = pic + "<<area 0.10 0.20 0.30 0.40 [[Courtyard]]>>"
    assert (await check("first-area", one))["credited"]

    assert "lead to 1 scene." in (await check("two-areas", one))["problems"][0]
    overlapping = one + "\n<<area 0.30 0.30 0.30 0.40 [[Wall]]>>"
    assert "overlap" in (await check("two-areas", overlapping))["problems"][0]
    two = one + "\n<<area 0.60 0.20 0.40 0.40 [[Wall]]>>"
    assert (await check("two-areas", two))["credited"]

    await _earn("outlines", "phone", tutorial=T10)
    assert (await tutorials.progress(PLAYER))["tutorials"][T10]["finishedAt"]


async def test_the_story_tab_quest_reads_the_stylesheet_details_and_javascript(db, images):
    await _quests_done(db, *EASY_PEASY, T9, T10, story="s9")
    images.update({"left.webp", "right.webp"})
    start = {"name": "Start", "text": "The river. [[Gate]]"}
    gate = {"name": "Gate", "text": "The gate."}

    async def check(step, *scenes, css="", script=""):
        await _story(db, "s9", "The River", [start, gate, *scenes], when="2026-12-10T12:00:00Z")
        await db.twine_stories.update_one({"address": PLAYER, "storyId": "s9"},
                                          {"$set": {"storyData": {"stylesheet": css, "script": script}}})
        return await tutorials.attempt(PLAYER, T11, step, "s9")

    assert "still empty" in (await check("own-look"))["problems"][0]
    assert "no colour or font" in (await check("own-look", css=".passage { margin: 0; }"))["problems"][0]
    outside = await check("own-look", css=".passage { color: red; background: url(https://x.example/a.png); }")
    assert outside["problems"]
    platform = await check("own-look", css=".wud-hotspot { color: red; }")
    assert "platform's part" in platform["problems"][0]
    look = ".passage { color: #e8d9b0; font-family: Georgia, serif; }"
    assert (await check("own-look", css=look))["credited"]

    row = {"name": "Gate", "text": '<div class="row">[img[left.webp]][img[right.webp]]</div>'}
    assert "No scene shows two pictures" in (await check("side-by-side", css=look))["problems"][0]
    unstyled = await check("side-by-side", row, css=look)
    assert unstyled["problems"][0].startswith("The Story Stylesheet has no rule for .row yet")
    styled = look + " .row { display: flex; gap: 8px; } .row img { width: 50%; margin: 0; }"
    assert (await check("side-by-side", {**row, "name": "Bridge"}, css=styled))["credited"]

    broken = await check("details", {"name": "Bridge", "text": "[[Ledge]] [[Gate]]"})
    assert broken["problems"][:2] == ["Your story has 1 broken link. Fix each: make the scene, point the link at "
                                      "one that exists, or remove it.", 'Bridge leads to "Ledge", which doesn\'t exist.']
    assert (await check("details", {"name": "Bridge", "text": "[[Gate]]"}))["credited"]
    await _earn("find-replace", tutorial=T11)

    assert "isn't empty" in (await check("no-javascript", script="/* later */"))["problems"][0]
    done = await check("no-javascript", script="  \n")
    assert done["credited"] and done["finished"]


async def test_the_text_quest_reads_font_size_inset_and_ornament(db):
    await _quests_done(db, *EASY_PEASY, T9, T10, T11, story="s9")

    async def check(step, css, text="The river."):
        await _story(db, "s9", "The River", [{"name": "Start", "text": text}], when="2026-12-10T12:00:00Z")
        await db.twine_stories.update_one({"address": PLAYER, "storyId": "s9"},
                                          {"$set": {"storyData": {"stylesheet": css}}})
        return await tutorials.attempt(PLAYER, T12, step, "s9")

    assert "no font size" in (await check("font-size", ".passage { color: red; }"))["problems"][0]
    assert (await check("font-size", "/* big */ .passage { font-size: 1.15em; }"))["credited"]

    assert "still inset" in (await check("flush", ":root { --scene-gutter: 12px; }"))["problems"][0]
    assert "still inset" in (await check("flush", "/* :root { --scene-gutter: 0px; } */"))["problems"][0]
    assert (await check("flush", ":root{--scene-gutter:0}"))["credited"]

    text = '<div class="text">The river is wide.</div>'
    assert "No scene uses a class" in (await check("own-inset", ".text { padding: 0 24px; }"))["problems"][0]
    assert "No class of yours has an inset" in (await check("own-inset", ".other { padding: 4px; }", text))["problems"][0]
    platform = await check("own-inset", ".text { padding: 0 24px; } .wud-hotspot { margin: 0; }", text)
    assert "platform's part" in platform["problems"][0]
    assert (await check("own-inset", "@media (min-width: 600px) { .text { padding: 0 48px; } }", text))["credited"]
    await _earn("new-lines", tutorial=T12)

    opening = '<p class="opening">Long ago.</p>'
    assert "No fancy rule yet" in (await check("fancy", ".opening { color: red; }", opening))["problems"][0]
    assert "No fancy rule yet" in (await check("fancy", ".unused::first-letter { font-size: 3em; }", opening))["problems"][0]
    done = await check("fancy", ".opening::first-letter { float: left; font-size: 3em; }", opening)
    assert done["credited"] and done["finished"]


async def test_the_both_ways_quest_wants_a_crossing_and_a_value_instead_of_copies(db):
    await _quests_done(db, *EASY_PEASY, T9, T10, T11, T12, story="s9")
    start = {"name": "Start", "text": "[[Take the forest path|Forest]] [[Climb the hills|Hills]]"}

    def pair(forest="", hills="", on="[[Wade the ford|Ford]] [[Head for the tower|Tower]]"):
        return [{"name": "Forest", "text": f"{forest}Pines. {on}"}, {"name": "Hills", "text": f"{hills}Wind. {on}"}]

    async def check(step, *scenes):
        await _story(db, "s9", "The Ford", list(scenes), when="2026-12-10T12:00:00Z")
        return await tutorials.attempt(PLAYER, T13, step, "s9")

    ford, tower = {"name": "Ford", "text": "Cold water."}, {"name": "Tower", "text": "Old stones."}
    one = await check("two-pairs", {"name": "Start", "text": "[[Take the forest path|Forest]]"}, *pair()[:1], ford, tower)
    assert one["problems"][0].startswith("Start leads to 1 scene so far")
    apart = [{"name": "Forest", "text": "[[Ford]]"}, {"name": "Hills", "text": "[[Tower]]"}]
    assert "don't lead to the same scenes" in (await check("two-pairs", start, *apart, ford, tower))["problems"][0]
    once = await check("two-pairs", start, *pair(on="[[Ford]]"), ford)
    assert "meet only at Ford" in once["problems"][0]
    home = await check("two-pairs", start, *pair(on="[[Ford]] [[Again|Start]]"), ford)
    assert home["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    empty = await check("two-pairs", start, *pair(), ford, {"name": "Tower", "text": ""})
    assert "Tower is still empty" in empty["problems"][0]
    assert (await check("two-pairs", start, *pair(), ford, tower))["credited"]

    forgot = await check("no-copies", start, *pair(), ford, tower)
    assert "Nothing remembers" in forgot["problems"][0]
    sets = dict(forest='<<set $path to "forest">>', hills='<<set $path to "hills">>')
    asks = {"name": "Ford", "text": '<<if $path is "forest">>Pine needles.<<else>>Aching legs.<</if>>'}
    half = await check("no-copies", start, *pair(**sets), asks, tower)
    assert "Tower doesn't ask yet" in half["problems"][0]
    both = {"name": "Tower", "text": '<<switch $path>><<case "forest">>Pines.<<default>>Wind.<</switch>>'}
    assert (await check("no-copies", start, *pair(**sets), asks, both))["credited"]
    await _earn("four-journeys", tutorial=T13)
    assert (await tutorials.progress(PLAYER))["tutorials"][T13]["finishedAt"]


async def test_the_loop_quest_wants_a_ring_and_its_rounds_counted(db):
    await _quests_done(db, *EASY_PEASY, T9, T10, T11, T12, T13, story="s9")
    start = {"name": "Start", "text": "<<set $rounds to 0>>[[Enter the maze|Hall]]"}
    stairs = {"name": "Stairs", "text": "Steps. [[Go down|Cellar]]"}

    def ring(hall="", cellar=""):
        return [{"name": "Hall", "text": f"{hall}A hall. [[Go left|Stairs]]"}, stairs,
                {"name": "Cellar", "text": f"Damp. [[Go up|Hall]]{cellar}"}]

    async def check(step, *scenes):
        await _story(db, "s9", "The Maze", list(scenes), when="2026-12-10T12:00:00Z")
        return await tutorials.attempt(PLAYER, T14, step, "s9")

    nowhere = await check("ring", {"name": "Start", "text": "Dark."}, *ring())
    assert nowhere["problems"][0].startswith("Start doesn't lead anywhere")
    line = await check("ring", start, {"name": "Hall", "text": "[[Go left|Stairs]]"}, {**stairs, "text": "End."})
    assert "No way leads back round" in line["problems"][0]
    two = await check("ring", start, {"name": "Hall", "text": "[[Go left|Stairs]]"}, {**stairs, "text": "[[Up|Hall]]"})
    assert "Hall and Stairs lead round to each other - a loop of 2 scenes" in two["problems"][0]
    lost = await check("ring", start, *ring(cellar=" [[Dig|Mine]]"))
    assert '"Mine", but there\'s no scene' in lost["problems"][0]
    home = await check("ring", start, *ring(cellar=" [[Again|Start]]"))
    assert home["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    assert (await check("ring", start, *ring()))["credited"]

    assert "Nothing counts the rounds" in (await check("count-rounds", start, *ring()))["problems"][0]
    temp = await check("count-rounds", start, *ring(hall="<<set _rounds += 1>>"))
    assert "_rounds is forgotten" in temp["problems"][0]
    bare = {"name": "Start", "text": "[[Enter the maze|Hall]]"}
    unstarted = await check("count-rounds", bare, *ring(hall="<<set $rounds += 1>>"))
    assert "$rounds starts as nothing" in unstarted["problems"][0]
    unasked = await check("count-rounds", start, *ring(hall="<<set $rounds to $rounds + 1>>"))
    assert "no scene of the loop asks for it" in unasked["problems"][0]
    counted = "<<set $rounds += 1>><<if $rounds gt 1>>Your marks.<</if>>"
    assert (await check("count-rounds", start, *ring(hall=counted)))["credited"]

    await _earn("out-or-never", tutorial=T14)
    assert (await tutorials.progress(PLAYER))["tutorials"][T14]["finishedAt"]


async def test_the_dice_quest_wants_rolls_in_text_and_clicks_a_jump_and_growing_danger(db):
    await _quests_done(db, *EASY_PEASY, T9, T10, T11, T12, T13, T14, story="s9")
    start = {"name": "Start", "text": "<<set $danger to 0>>[[Cross|Bridge]]"}

    async def check(step, bridge, *more, first=start):
        scenes = [first, {"name": "Bridge", "text": bridge + " [[Go on|Road]]"}, {"name": "Road", "text": "Dust."}]
        await _story(db, "s9", "The Gap", scenes + list(more), when="2026-12-10T12:00:00Z")
        return await tutorials.attempt(PLAYER, T15, step, "s9")

    assert "No scene rolls the dice" in (await check("roll", "A bridge."))["problems"][0]
    in_button = '<<button "Roll">><<set $roll to random(1, 6)>><<goto "Road">><</button>>'
    assert "No scene rolls the dice" in (await check("roll", in_button))["problems"][0]
    rolled = "<<set $roll to random(1, 6)>>You roll $roll. <<if $roll gte 4>>It holds.<<else>>It snaps.<</if>>"
    assert (await check("roll", rolled))["credited"]

    jump_gap = ('<<button "Jump the gap">><<if random(1, 6) gte 4>><<goto "Far Side">><<else>>'
                '<<goto "Fall">><</if>><</button>>')
    assert "No button rolls on its click" in (await check("click-roll", rolled))["problems"][0]
    one_way = '<<button "Jump">><<if random(1, 6) gte 4>><<goto "Far Side">><</if>><</button>>'
    single = await check("click-roll", one_way, {"name": "Far Side", "text": "Made it."})
    assert "Bridge's button rolls, but leads on to 1 scene" in single["problems"][0]
    missing = await check("click-roll", jump_gap, {"name": "Far Side", "text": "Made it."})
    assert "\"Fall\", but there's no scene" in missing["problems"][0] and "+ New" in missing["problems"][0]
    sides = [{"name": "Far Side", "text": "Made it."}, {"name": "Fall", "text": "Down."}]
    assert (await check("click-roll", jump_gap, *sides))["credited"]

    doors = [{"name": n, "text": "Behind the door."} for n in ("Treasure", "Trap", "Empty")]
    assert "No button jumps at random" in (await check("fate", jump_gap, *sides))["problems"][0]
    two = '<<button "Open a door">><<goto `either("Treasure", "Trap")`>><</button>>'
    assert "reaches 2 scenes - list at least 3" in (await check("fate", two, *doors))["problems"][0]
    three = '<<button "Open a door">><<goto `either("Treasure", "Trap", "Empty")`>><</button>>'
    home = '<<button "Open a door">><<goto `either("Treasure", "Trap", "Start")`>><</button>>'
    assert (await check("fate", home, *doors))["problems"] == [tutorials.NO_WAY_BACK_TO_START]
    assert (await check("fate", three, *doors))["credited"]

    assert "No roll gets harder" in (await check("danger", rolled))["problems"][0]
    guard = "<<set $danger += 1>><<if random(1, 6) gt $danger>>You slip past.<<else>>The guard turns.<</if>>"
    unstarted = await check("danger", guard, first={"name": "Start", "text": "[[Cross|Bridge]]"})
    assert "$danger starts as nothing" in unstarted["problems"][0]
    reset = await check("danger", "<<set $danger to 0>>" + guard)
    assert "Bridge sets $danger back to a number" in reset["problems"][0]
    in_start = await check("danger", "A bridge.", first={"name": "Start", "text": "<<set $danger to 0>>" + guard})
    assert "Start sets $danger back to a number" in in_start["problems"][0]
    elseif = ("<<set $danger += 1>><<if $tired>>You rest.<<elseif either(1, 2, 3, 4, 5, 6) gt $danger>>"
              "You slip past.<<else>>The guard turns.<</if>>")
    done = await check("danger", elseif)
    assert done["credited"] and done["finished"]


async def test_the_list_quest_wants_radio_buttons_a_checkbox_lists_and_the_pick_read(db):
    await _quests_done(db, *EASY_PEASY, *STORYTELLER[:-1], story="s9")
    start = {"name": "Start", "text": "[[Walk on|Crossroads]]"}
    radios = '<label><<radiobutton "$path" "north">> North</label> <label><<radiobutton "$path" "south">> South</label>'
    box = '<label><<checkbox "$careful" false true>> Move carefully</label>'
    lists = ('<<listbox "$weapon">><<option "Sword" "sword">><<option "Bow" "bow">><</listbox>>'
             '<<cycle "$stance">><<option "Defensive" "defensive">><<option "Bold" "bold">><</cycle>>')

    async def check(step, crossroads, *more):
        scenes = [start, {"name": "Crossroads", "text": crossroads}, *more]
        await _story(db, "s9", "The Crossroads", scenes, when="2026-12-11T12:00:00Z")
        return await tutorials.attempt(PLAYER, T16, step, "s9")

    assert "No scene offers radio buttons" in (await check("radio", "Wind."))["problems"][0]
    alone = await check("radio", '<label><<radiobutton "$path" "north">> North</label>')
    assert "radio button alone in its group" in alone["problems"][0]
    bare = await check("radio", '<<radiobutton "$path" "north">> North <<radiobutton "$path" "south">> South')
    assert "inside a <label>" in bare["problems"][0]
    twice = await check("radio", radios + " [[North|Road]]", {"name": "Road", "text": "Dust."})
    assert "'North' is in this scene twice" in twice["problems"][0]
    assert (await check("radio", radios))["credited"]

    assert "No scene offers a checkbox" in (await check("checkbox", radios))["problems"][0]
    assert (await check("checkbox", radios + box))["credited"]

    one = '<<listbox "$weapon">><<option "Sword" "sword">><</listbox>>'
    assert "drop-down offers one option" in (await check("lists", radios + box + one))["problems"][0]
    no_cycle = await check("lists", radios + box + lists.split("<<cycle")[0])
    assert "No scene offers a cycle" in no_cycle["problems"][0]
    assert (await check("lists", radios + box + lists))["credited"]

    road = {"name": "Road", "text": "Dust."}
    unread = await check("read-pick", radios + box + lists + " [[Set out|Road]]", road)
    assert "no other scene asks for it yet" in unread["problems"][0]
    read = {"name": "Road", "text": '<<if $path is "north">>The wind bites.<<else>>Sun.<</if>> Your $weapon is ready.'}
    done = await check("read-pick", radios + box + lists + " [[Set out|Road]]", read)
    assert done["credited"] and done["finished"]


async def test_the_version_quest_wants_a_copy_a_change_and_tags_apart(db):
    await _quests_done(db, *EASY_PEASY, *STORYTELLER[:-1], story="s9")
    scenes = [{"name": "Start", "text": "[[Walk on|Road]]"}, {"name": "Road", "text": "Dust."}]

    async def tag(story_id, *tags):
        await db.twine_stories.update_one({"address": PLAYER, "storyId": story_id},
                                          {"$set": {"storyData.tags": list(tags)}})

    await _story(db, "s9", "The Road", scenes)
    assert "Duplicate" in (await tutorials.attempt(PLAYER, T17, "duplicate"))["problems"][0]
    assert "No copy of The Road" in (await tutorials.attempt(PLAYER, T17, "duplicate", "s9"))["problems"][0]
    await _story(db, "s10", "The Road 1", scenes, ifid="IFID-2")
    assert (await tutorials.attempt(PLAYER, T17, "duplicate", "s10"))["credited"]

    same = await tutorials.attempt(PLAYER, T17, "change-copy", "s10")
    assert "are still the same" in same["problems"][0]
    await _story(db, "s10", "The Road 1", [*scenes, {"name": "Inn", "text": "Ale."}], ifid="IFID-2")
    assert (await tutorials.attempt(PLAYER, T17, "change-copy", "s10"))["credited"]

    assert "The Road 1 has no story tag" in (await tutorials.attempt(PLAYER, T17, "tag-versions"))["problems"][0]
    await tag("s10", "v2")
    assert "The Road has no story tag" in (await tutorials.attempt(PLAYER, T17, "tag-versions"))["problems"][0]
    await tag("s9", "v2")
    assert "carry the same tags" in (await tutorials.attempt(PLAYER, T17, "tag-versions"))["problems"][0]
    await tag("s9", "v1")
    assert (await tutorials.attempt(PLAYER, T17, "tag-versions"))["credited"]
    await _earn("filter", tutorial=T17)
    assert (await tutorials.progress(PLAYER))["tutorials"][T17]["finishedAt"]


async def test_the_real_story_quest_reads_storyinit_as_the_submit_check_does(db, images):
    from tests.test_starter_template import _template

    await _quests_done(db, *EASY_PEASY, *STORYTELLER, story="s9")
    template = _template()

    async def save(*edits):
        passages = [dict(p) for p in template["passages"]]
        init = next(p for p in passages if p["name"] == "StoryInit")
        for old, new in edits:
            assert old in init["text"], old
            init["text"] = init["text"].replace(old, new)
        await db.twine_stories.update_one(
            {"address": PLAYER, "storyId": "s9"},
            {"$set": {"address": PLAYER, "storyId": "s9", "name": "The Salt Road", "ifid": "IFID-18",
                      "lastUpdate": "2026-12-11T12:00:00Z", "storyData": template["storyData"], "passages": passages}},
            upsert=True)

    async def check(step):
        return await tutorials.attempt(PLAYER, T18, step, "s9")

    await _story(db, "s9", "The Salt Road", [{"name": "Start", "text": "Sand."}])
    assert "Library > Import" in (await tutorials.attempt(PLAYER, T18, "template"))["problems"][0]
    assert "it isn't the starter template" in (await check("template"))["problems"][0]
    await save()
    assert (await check("template"))["credited"]

    assert "still the template's \"My Wudlands Story\"" in (await check("title"))["problems"][0]
    title = ("'My Wudlands Story'", "'The Salt Road'")
    teaser = ("'A short teaser for the story list.'", "'A caravan, a storm, and a debt.'")
    pen = ("'Your pen name'", "'Ash Wren'")
    await save(title, teaser)
    assert "$meta_author is still the template's" in (await check("title"))["problems"][0]
    await save(title, teaser, ("'Your pen name'", "''"))
    assert "$meta_author must be non-empty" in (await check("title"))["problems"][0]
    await save(title, teaser, pen)
    assert (await check("title"))["credited"]

    assert "still lists the template's" in (await check("genres"))["problems"][0]
    await save(title, teaser, pen, ("['adventure', 'island']", "['adventure', 'no-such-genre']"))
    assert "no-such-genre" in (await check("genres"))["problems"][0]
    genres = ("['adventure', 'island']", "['travel', 'survival']")
    await save(title, teaser, pen, genres)
    assert (await check("genres"))["credited"]

    assert "<<set $meta_quest to true>>" in (await check("practice"))["problems"][0]
    quest = ("<<set $gold to 0>>", "<<set $gold to 0>>\n<<set $meta_quest to true>>")
    await save(title, teaser, pen, genres, ("<<set $gold to 0>>", "<<set $meta_quest to 'yes'>>"))
    assert "practice story" in (await check("practice"))["problems"][0]
    await save(title, teaser, pen, genres, quest)
    assert (await check("practice"))["credited"]

    assert "StoryInit shows no picture" in (await check("cover"))["problems"][0]
    cover = ("<<set $gold to 0>>", "<<set $gold to 0>>\n[img[cover.webp]]")
    images.add("cover.webp")
    await save(title, teaser, pen, genres, quest, cover)
    assert (await check("cover"))["credited"]

    await save(title, teaser, pen, genres, quest, cover, ("<<set $meta_maxCharNum to 1>>", "<<set $meta_maxCharNum to 9>>"))
    assert "$meta_maxCharNum must be a whole number from 1 to 4" in (await check("values"))["problems"][0]
    await save(title, teaser, pen, genres, cover, ("<<set $meta_access to 'trial'>>", "<<set $meta_access to 'free'>>"))
    assert "Keep <<set $meta_quest to true>>" in (await check("values"))["problems"][0]
    await save(title, teaser, pen, genres, quest, cover)
    done = await check("values")
    assert done["credited"] and done["finished"]


async def _save_template(db, scenes=None, endings=None, init_edits=(), tags=None, script=""):
    """The starter template as the editor imports it, saved as the player's story s9: StoryInit
    with a title, a pen name and $meta_quest true, then `init_edits` (old, new) in StoryInit,
    `endings` as its $meta_endings, `scenes` (name -> text) changed or added, `tags` (name ->
    tags) on them and `script` as its Story JavaScript."""
    from tests.test_starter_template import _template

    template = _template()
    passages = [dict(p) for p in template["passages"]]
    by_name = {p["name"]: p for p in passages}
    edits = [("'My Wudlands Story'", "'The Salt Road'"), ("'Your pen name'", "'Ash Wren'"),
             ("<<set $gold to 0>>", "<<set $gold to 0>>\n<<set $meta_quest to true>>"), *init_edits]
    for old, new in edits:
        assert old in by_name["StoryInit"]["text"], old
        by_name["StoryInit"]["text"] = by_name["StoryInit"]["text"].replace(old, new)
    if endings is not None:
        init = by_name["StoryInit"]["text"]
        start, end = init.index("<<set $meta_endings"), init.index("]>>", init.index("<<set $meta_endings")) + 3
        listed = ", ".join(f'"{e}"' for e in endings)
        by_name["StoryInit"]["text"] = init[:start] + f"<<set $meta_endings to [{listed}]>>" + init[end:]
    for name, text in (scenes or {}).items():
        if name in by_name:
            by_name[name]["text"] = text
        else:
            passages.append({"id": name, "name": name, "tags": [], "text": text})
    for p in passages:
        if p["name"] in (tags or {}):
            p["tags"] = tags[p["name"]]
    await db.twine_stories.update_one(
        {"address": PLAYER, "storyId": "s9"},
        {"$set": {"address": PLAYER, "storyId": "s9", "name": "The Salt Road", "ifid": "IFID-19",
                  "lastUpdate": "2026-12-11T12:00:00Z", "storyData": {**template["storyData"], "script": script},
                  "passages": passages}},
        upsert=True)


async def test_the_endings_quest_reads_the_submit_checks_endings(db):
    await _quests_done(db, *EASY_PEASY, *STORYTELLER, T18, story="s9")

    async def save(scenes=None, endings=None):
        await _save_template(db, scenes, endings)

    async def check(step):
        return await tutorials.attempt(PLAYER, T19, step, "s9")

    await save()
    assert 'Arrival ends in a plain "success"' in (await check("success"))["problems"][0]
    arrived = 'You arrive. <<set $isEnding to "success:arrived">>'
    await save({"Arrival": arrived + " [[Again|Lost]]"})
    assert "Arrival ends the story, so it leads nowhere" in (await check("success"))["problems"][0]
    await save({"Arrival": arrived})
    assert (await check("success"))["credited"]

    lost = 'You lose your way. <<set $isEnding to "failure:lost_way">>'
    assert 'Lost ends in a plain "failure"' in (await check("failure"))["problems"][0]
    await save({"Arrival": arrived, "Lost": lost})
    assert (await check("failure"))["credited"]

    unlisted = await check("list")
    assert "$meta_endings list in StoryInit doesn't hold" in unlisted["problems"][0]
    listed = ["success:arrived", "failure:lost_way", "failure:ran_away"]
    await save({"Arrival": arrived, "Lost": lost}, listed)
    assert (await check("list"))["credited"]

    scenes = {"Arrival": arrived, "Lost": lost}
    assert "Retreat leads to no scenes so far" in (await check("retreat"))["problems"][0]
    away = {"Retreat": "You turn back. [[Flee into the dunes|Dunes]] [[Hide in the wreck|Wreck]]",
            "Dunes": 'Sand everywhere. <<set $isEnding to "failure:ran_away">>',
            "Wreck": 'Safe in the dark. <<set $isEnding to "success:hid">>'}
    await save({**scenes, **away}, [*listed, "success:hid"])
    assert "ending of the Retreat story" in (await check("retreat"))["problems"][0]
    away["Wreck"] = 'Safe in the dark. <<set $isEnding to "failure:ran_away">>'
    await save({**scenes, **away, "Start": "Your story begins. [[Go on|Arrival]] [[Give up|Lost]] [[Run|Retreat]]"},
               listed)
    assert "leads to Retreat" in (await check("retreat"))["problems"][0]
    await save({**scenes, **away}, listed)
    assert (await check("retreat"))["credited"]

    await save({**scenes, **away, "LastResort": "The path collapses."}, listed)
    assert "LastResort must contain" in (await check("all-endings"))["problems"][0]
    await save({**scenes, **away}, listed)
    done = await check("all-endings")
    assert done["credited"] and done["finished"]


async def test_the_party_quest_wants_one_hero_a_party_then_a_legend(db):
    await _quests_done(db, *EASY_PEASY, *STORYTELLER, T18, T19, story="s9")
    hero = json.loads(tutorials.HERO_EXAMPLE)[0]
    elara = {**hero, "firstName": "Elara", "lastName": "Moonwhisper", "race": "elf", "gender": "f"}

    async def check(step, party=None, scenes=None, init=()):
        more = dict(scenes or {})
        if party is not None:
            more["TestCharacters"] = json.dumps(party)
        await _save_template(db, more, init_edits=init)
        return await tutorials.attempt(PLAYER, T20, step, "s9")

    assert "No TestCharacters scene yet" in (await check("one-hero"))["problems"][0]
    bad = await check("one-hero", [{**hero, "equipment": ["sword"]}])
    assert "not items in the game: sword" in bad["problems"][0]
    two = await check("one-hero", [hero, elara])
    assert "at most 1 character" in two["problems"][0]  # the template's $meta_maxCharNum is 1
    assert "No scene reads the first hero" in (await check("one-hero", [hero]))["problems"][0]
    reads = {"Start": '$char[0].name looks around. <<if $char[0].equipment.includes("rope")>>A rope!<<else>>None.'
                      "<</if>> [[Go on|Arrival]] [[Give up|Lost]]"}
    assert (await check("one-hero", [hero], reads))["credited"]

    party_size = [("<<set $meta_maxCharNum to 1>>", "<<set $meta_maxCharNum to 3>>")]
    one = await check("party", [hero], reads, party_size)
    assert "holds 1 hero - this step wants 2 to 3" in one["problems"][0]
    loops = {"Start": "<<for _i, _c range $char>>_c.name nods. <</for>>$lead.name leads. [[Go on|Arrival]] [[Give up|Lost]]"}
    assert "goes through the whole party" in (await check("party", [hero, elara], reads, party_size))["problems"][0]
    assert (await check("party", [hero, elara], loops, party_size))["credited"]

    assert "has a Legend value yet" in (await check("legend", [hero], loops))["problems"][0]
    merciful = [{**hero, "mercy": 30}]
    assert "asks for a Legend value" in (await check("legend", merciful, loops))["problems"][0]
    spares = {"Start": "<<if $lead.mercy gt 20>>You spare him.<<set $lead.mercy += 2>><<else>>You strike."
                       "<<set $lead.cruelty += 2>><</if>> [[Go on|Arrival]] [[Give up|Lost]]"}
    done = await check("legend", merciful, spares)
    assert done["credited"] and done["finished"]


def test_a_roll_in_an_elseif_counts():
    assert tutorials._rolls("<<if $x>>a<<elseif random(1, 6) gt 3>>b<</if>>")
    assert not tutorials._rolls("<<if $x>>a<<elseif $y>>b<</if>>")


def test_a_visit_count_counts_the_rounds_too():
    texts = {"Start": "[[In|Hall]]", "Hall": '<<if visited("Hall") gte 3>>[[Out|Daylight]]<</if>> [[On|Stairs]]',
             "Stairs": "[[On|Cellar]]", "Cellar": "[[Up|Hall]]", "Daylight": "Sun."}
    doc = {"passages": [{"name": n, "text": t} for n, t in texts.items()]}
    problems, loop, _ = tutorials._loop(doc, "Start", 3)
    assert not problems and loop == ["Hall", "Stairs", "Cellar"]
    problems, counts = tutorials._round_counter(texts, "Start", loop)
    assert not problems and counts(' visited("Hall") gte 3')
    assert tutorials._if_blocks("<<if $a>>x<<if $b>>y<</if>>z<</if>>") == [(" $b", "y"), (" $a", "x<<if $b>>y<</if>>z")]


def _template_text(name):
    from tests.test_starter_template import _template

    return next(p["text"] for p in _template()["passages"] if p["name"] == name)


async def test_the_write_once_quest_pastes_an_include_a_footer_and_a_widget(db):
    await _quests_done(db, *EASY_PEASY, *STORYTELLER, T18, T19, T20, story="s9")
    start, lost = _template_text("Start"), _template_text("Lost")

    async def check(step, scenes=None, tags=None):
        await _save_template(db, scenes, tags=tags)
        return await tutorials.attempt(PLAYER, T21, step, "s9")

    party = "Your companions follow you in silence."
    assert "No scene pulls another in yet" in (await check("include"))["problems"][0]
    once = {"Start": '<<include "Party">>\n' + start}
    assert "no scene is called Party" in (await check("include", once))["problems"][0]
    assert "is pulled into 1 scene" in (await check("include", {**once, "Party": party}))["problems"][0]
    twice = {**once, "Lost": '<<include "Party">>\n' + lost, "Party": party}
    linked = {**twice, "Start": twice["Start"] + " [[Rest a while|Party]]"}
    assert "a scene of its own, not a part" in (await check("include", linked))["problems"][0]
    assert (await check("include", twice))["credited"]

    assert "No PassageHeader or PassageFooter" in (await check("frame"))["problems"][0]
    assert "PassageFooter leads on" in (await check("frame", {"PassageFooter": "[[Home|Start]]"}))["problems"][0]
    assert (await check("frame", {"PassageFooter": "The wind howls over the moor."}))["credited"]

    widget = {"Tables": '<<widget "hurt">>Ouch.<</widget>>'}
    tagged = {"Tables": ["widget"]}
    assert "No widget yet" in (await check("widget"))["problems"][0]
    assert "<<hurt>> uses no argument" in (await check("widget", widget, tagged))["problems"][0]
    widget = {"Tables": '<<widget "hurt">>You lose _args[0] torches.<</widget>>'}
    one = {**widget, "Start": "<<hurt 2>>\n" + start}
    assert "with an argument in 1 scene" in (await check("widget", one, tagged))["problems"][0]
    held = await check("widget", {**one, "Lost": "<<hurt $n>>\n" + lost}, tagged)
    assert "Lost calls it without a written-out argument" in held["problems"][0]
    done = await check("widget", {**one, "Lost": '<<hurt "two">>\n' + lost}, tagged)
    assert done["credited"] and done["finished"], done["problems"]


async def test_the_full_check_quest_wants_nothing_refused_then_nothing_waiting(db):
    await _quests_done(db, *EASY_PEASY, *STORYTELLER, T18, T19, T20, T21, story="s9")
    start = _template_text("Start")

    async def check(step, scenes=None, script=""):
        await _save_template(db, scenes, script=script)
        return await tutorials.attempt(PLAYER, T22, step, "s9")

    refused = await check("refusals", {"Start": "<<script>>alert(1)<</script>>\n" + start})
    assert refused["problems"][0] == "The submit check refuses:" and len(refused["problems"]) > 1
    assert (await check("refusals"))["credited"]

    waits = await check("waiting", script="setup.x = 1;")
    assert "would wait for these" in waits["problems"][0] and "Story JavaScript" in waits["problems"][1]
    done = await check("waiting")
    assert done["credited"] and done["finished"]


async def test_the_key_to_wallet_quest_passes_once_a_wallet_signed_in(db, monkeypatch):
    from datetime import datetime, timezone

    await _quests_done(db, *EASY_PEASY, *STORYTELLER, T18, T19, T20, T21, T22, story="s9")
    now = datetime.now(timezone.utc)
    await db.key_accounts.insert_one({"_id": PLAYER, "address": PLAYER, "createdAt": now, "lastVisitAt": now,
                                      "walletLoginAt": None})
    try:
        # A set marked walletNeeded earns nothing for a key account (Set 4 on; none yet).
        the_set = tutorials._TUTORIALS[T23][0]
        monkeypatch.setitem(the_set, "walletNeeded", True)
        gated = await tutorials.attempt(PLAYER, T23, "words")
        assert "needs a wallet" in gated["problems"][0] and not gated["credited"]
        monkeypatch.delitem(the_set, "walletNeeded")

        assert (await tutorials.attempt(PLAYER, T23, "words"))["credited"]
        key = await tutorials.attempt(PLAYER, T23, "signed")
        assert "No wallet has signed in" in key["problems"][0]
        await db.key_accounts.update_one({"_id": PLAYER}, {"$set": {"walletLoginAt": now}})
        done = await tutorials.attempt(PLAYER, T23, "signed")
        assert done["credited"] and done["finished"]
    finally:
        await db.key_accounts.delete_one({"_id": PLAYER})


def test_three_sets_of_eight_eight_and_seven_quests():
    sizes = [len(s["tutorials"]) for s in tutorials._DATA["sets"]]
    assert sizes == [8, 8, 7]
    assert [t["id"] for t in tutorials._DATA["sets"][2]["tutorials"]] == [T17, T18, T19, T20, T21, T22, T23]


async def test_a_key_player_gives_16_quest_stars_and_the_rest_wait_for_a_wallet(db):
    """A login key gives its heroes at most 16 quest stars, oldest quest first: exactly the
    three figures of Uncharted's start (5 + 6 + 3, then 2 of the next 3), so its three gifts
    and no figure past them. The rest wait, none lost, and join the sky once a wallet signed
    in - the 17th fills the fourth figure then, with its gift."""
    from datetime import datetime, timezone

    from backend import key_accounts

    now = datetime.now(timezone.utc)
    await db.key_accounts.insert_one({"_id": PLAYER, "address": PLAYER, "createdAt": now, "lastVisitAt": now,
                                      "walletLoginAt": None})
    await _hero(db, "hero-a")
    order = [t["id"] for t in tutorials._ORDER]
    quests = order[:20]

    async def finish(ids):
        await db.tutorial_progress.update_one(
            {"_id": PLAYER},
            {"$set": {"address": PLAYER, **{f"tutorials.{t}.finishedAt": "2026-12-11T10:00:00Z" for t in ids},
                      **{f"tutorials.{t}.starAt": "2026-12-11T10:00:00Z" for t in ids}}},
            upsert=True)

    # Ten first, then ten more: the second claim gives only the six that fit.
    await finish(list(reversed(quests[:10])))
    first = await tutorials.claim_open_stars(PLAYER, "hero-a")
    assert first["claimed"] == quests[:10] and first["left"] == 0
    await finish(quests[10:])
    second = await tutorials.claim_open_stars(PLAYER, "hero-a")
    assert second["claimed"] == quests[10:16] and second["left"] == 4
    assert key_accounts.QUEST_STARS_WITHOUT_WALLET == 16

    held = [g async for g in db.player_gifts.find({"address": PLAYER})]
    assert len(held) == key_accounts.GIFTS_WITHOUT_WALLET
    filled = (await db.player_skies.find_one({"_id": PLAYER}))["filled"]
    assert len(filled) == 3 and not any(m.get("keyFull") for m in filled.values())

    # Full: nothing more goes, nothing is lost.
    again = await tutorials.claim_open_stars(PLAYER, "hero-a")
    assert again["claimed"] == [] and again["left"] == 4
    waiting = [t for t, v in again["progress"]["tutorials"].items() if v["star"] and not v["claimedBy"]]
    assert sorted(waiting, key=order.index) == quests[16:]

    # A wallet signs in: the four join the sky, the 17th fills the fourth figure - its gift too.
    await db.key_accounts.update_one({"_id": PLAYER}, {"$set": {"walletLoginAt": now}})
    last = await tutorials.claim_open_stars(PLAYER, "hero-a")
    assert last["claimed"] == quests[16:] and last["left"] == 0
    filled = (await db.player_skies.find_one({"_id": PLAYER}))["filled"]
    assert len(filled) == 4 and not any(m.get("keyFull") for m in filled.values())
    assert await db.player_gifts.count_documents({"address": PLAYER}) == 4
