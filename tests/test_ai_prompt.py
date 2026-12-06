"""The opening text for AI chats (public/downloads/wudlands-ai-prompt.txt,
offered by the help quest): its example story passes today's submit check, put
into the starter template, without an error or a warning - so the prompt never
teaches an AI a form the check refuses or holds."""

import re
from pathlib import Path

from backend.auth_routes import _check_twine_syntax
from tests.test_starter_template import _story_from_twee, _template

PROMPT = Path(__file__).resolve().parent.parent / "public" / "downloads" / "wudlands-ai-prompt.txt"


def _prompt() -> str:
    return PROMPT.read_text(encoding="utf-8")


def _example_scenes() -> list[dict]:
    """The scenes after "A short example", up to the closing "My story:" line."""
    text = _prompt()
    example = text[text.index("\n:: ", text.index("A short example")):text.index("\nMy story:")]
    return _story_from_twee(example + '\n:: StoryData\n{"format": "SugarCube", "format-version": "2.37.3", "start": "Start"}\n')["passages"]


def test_the_example_passes_the_submit_check_in_the_starter_template():
    story = _template()
    keep = {"StoryInit", "Retreat", "LastResort"}
    scenes = _example_scenes()
    story["passages"] = [p for p in story["passages"] if p["name"] in keep] + scenes
    story["storyData"]["startPassage"] = next(p["id"] for p in scenes if p["name"] == "Start")
    init = next(p for p in story["passages"] if p["name"] == "StoryInit")
    init["text"] = (init["text"]
                    .replace("'My Wudlands Story'", "'The Shrine'")
                    .replace('  "failure",\n', '  "failure:waited",\n'))

    result = _check_twine_syntax(story)

    assert result["errors"] == []
    assert result["warnings"] == []
    assert not result["held"] and not result["hasCode"]


def test_the_example_shows_what_the_prompt_teaches():
    names = [p["name"] for p in _example_scenes()]
    assert names == ["Start", "Cave", "Shrine", "Camp"]
    text = "\n".join(p["text"] for p in _example_scenes())
    for form in ("<<button [[", "$lead.equipment.includes(", "+= ", "random(", "<<print $lead.name>>", '$isEnding to "'):
        assert form in text, form


def test_the_prompt_names_the_site_and_the_version():
    text = _prompt()
    assert "https://thewudlands.eu" in text
    assert "SugarCube 2.37.3" in text
    # One line per rule: no tab characters, and nothing a chat would mangle.
    assert "\t" not in text
    assert not re.search(r"[^\x00-\x7f]", text), "plain ASCII, so every chat window takes it as written"
