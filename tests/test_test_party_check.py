"""The editor's test party check (POST /api/auth/twine-test-party,
check_test_party in backend/routes/stories.py).

Test, Run here and Play in the editor send a story's TestCharacters scene
(and its StoryInit, for $meta_maxCharNum) before the story starts: the
submit's own party check, no login, nothing stored. With problems the editor
lists them and doesn't start; else the answer is $char as a story reads it.
"""

import json

from backend import legend
from backend.routes.stories import PartyCheckRequest, check_test_party, router
from backend.routes.deps import get_current_address
from backend.test_characters import equipment_for_story
from tests.test_twine_syntax import _TEST_PARTY, VALID_INIT

ELARA = {
    "firstName": "Elara", "lastName": "Moonwhisper", "race": "elf", "gender": "f",
    "birthsign": "hearthfinder_sigil",
    "might": 6, "agility": 13, "endurance": 8, "precision": 11,
    "will": 14, "insight": 15, "lore": 20, "presence": 12,
    "class1": "none", "classLvl1": 0, "class2": "none", "classLvl2": 0,
    "prof1": "alchemist", "profLvl1": 4, "prof2": "hunter", "profLvl2": 2, "prof3": "none", "profLvl3": 0,
    "equipment": ["bow_2", "dagger_1"],
    "mercy": 12,
}


async def _check(text: str, story_init: str | None = None) -> dict:
    return await check_test_party(PartyCheckRequest(testCharacters=text, storyInit=story_init))


async def test_a_good_party_comes_back_as_char():
    answer = await _check(_TEST_PARTY)

    assert answer["problems"] == []
    (grimjaw,) = answer["party"]
    assert grimjaw["id"] == "test1"
    assert grimjaw["name"] == "Grimjaw Ironfoot"
    assert grimjaw["might"] == 18
    # Every Legend value is there, 0 when left out.
    assert all(grimjaw[name] == 0 for name in legend.LEGEND_KEYS)
    # Each item with every lower tier and its family id: .includes("rope") and
    # .includes("warhammer_1") both hold, as on the server.
    assert grimjaw["equipment"] == ["warhammer_1", "warhammer", "rope_1", "rope"]
    assert answer["legendPairs"] == [list(pair) for pair in legend.LEGEND_PAIRS]


async def test_the_leader_comes_first_and_ids_follow_the_order():
    party = json.loads(_TEST_PARTY) + [ELARA]

    answer = await _check(json.dumps(party))

    assert [c["id"] for c in answer["party"]] == ["test1", "test2"]
    assert answer["party"][1]["mercy"] == 12
    assert answer["party"][1]["equipment"] == ["bow_2", "bow_1", "bow", "dagger_1", "dagger"]


def test_equipment_lists_lower_tiers_once():
    assert equipment_for_story(["torch_3", "torch_1"]) == ["torch_3", "torch_2", "torch_1", "torch"]


async def test_problems_are_listed_and_no_party_is_sent():
    broken = dict(ELARA, race="dragon", mercy=5, cruelty=3)

    answer = await _check(json.dumps([broken]))

    assert "party" not in answer
    assert answer["problems"] == ['TestCharacters, character 1 (Elara): "dragon" isn\'t a race in the game']


async def test_text_that_is_not_json_is_a_problem():
    answer = await _check("[{firstName: Grimjaw}]")

    assert answer["problems"][0].startswith("TestCharacters: not a valid list of characters (JSON)")


async def test_the_story_init_party_size_counts():
    party = json.dumps(json.loads(_TEST_PARTY) + [ELARA])

    # VALID_INIT sets $meta_maxCharNum to 1.
    answer = await _check(party, VALID_INIT)

    assert any("at most 1 character" in problem for problem in answer["problems"])
    assert (await _check(party))["problems"] == []


async def test_a_flood_of_problems_is_cut_short():
    answer = await _check(json.dumps([{}] * 500))

    assert len(answer["problems"]) == 21
    assert answer["problems"][-1] == "... and 481 more"


def test_the_check_needs_no_login():
    (route,) = [r for r in router.routes if getattr(r, "path", "") == "/api/auth/twine-test-party"]

    calls = [dependency.call for dependency in route.dependant.dependencies]
    assert get_current_address not in calls
