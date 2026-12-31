"""
Test runs (ARCHITECTURE.md "Test runs"): a submitted story played on
`engine-test` by its author or a reviewer, with the story's test party and no
effects: no Legend, items, XP, completed stories, plays or stats, and no real
character is touched. The first part of the control layer that drives an
engine: every click goes to the engine, and every answer is checked here
before the tester sees it ("Every click": distrust the engine).

Collections
-----------
test_runs       One doc per tester and story (`_id` tester:owner:storyId), so
                there is one test run per tester and story: Start again
                replaces it, End deletes it once it has ended. Holds the pinned story version, the run's own
                copy of the test party (equipment and bound runes can change during the run),
                the engine's frame (its saved state, the run's token and Cloud
                Run's affinity cookie), the scene as the tester last got it, a
                step counter `seq`, and what the run would have done (Legend
                changes, the scenes seen, how it ended, whether it jumped
                and which variables the tester set), and for the menu's list
                of the story's variables their order, the latest changed
                first (`varOrder`), those the last move changed (`varChanged`)
                and those the tester set that the story hasn't changed since
                (`varMine`). Skill checks (ARCHITECTURE.md "Skill checks") are
                rolled here with the run's test party: their harm stays on
                that copy for the rest of the run, a deed's Legend joins the
                run's Legend once per hero and skill (`deeds`), the last
                result is shown with the next scene (`checkResult`), and when
                the lead fell the run waits for a new lead (`pending`).
                Loot (ARCHITECTURE.md "Loot") is rolled here too, as for a
                player's first run of the story: `looted` holds what was
                searched already (once per run), `lootPoints`, `epics`
                and `leftovers` what the run used up, `found` what the scene shown now gave and
                `finds` everything so far. Nothing of it reaches a real hero.
test_break_log  One doc per Break the thread in a test run: the story, the
                scene it happened in, the tester's answers once given, when.
                Kept apart from the live stories' log.
story_snapshots The submitted story as Approve would paste it (widgets,
                includes, header and footer pasted in), pinned like a live
                story's version under its own prefix (`test:owner:storyId:hash`),
                so a resubmit never changes a running test. `runs`: the test
                runs that play this copy; it is deleted with the last of them
                (End, or a new run on another version, 2026-12-21).

Every write that moves a run is conditional on `seq` and the run's token, so
a double click, a second tab or Start again in between can never apply a
click twice or to the wrong run. A run left alone for TEST_RUN_DAYS counts as
ended (abandoned) when read; scripts/cleanup_test_runs.py deletes those, run
by hand now and then.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from backend import cloud_log, engine_client, items_catalog, loot, roles, scene_html, skill_checks, twine_images
from backend.db import get_database, transactional
from backend.story_rules import EQUIPMENT_FIELD, ITEM_IDS, LEGEND_FIELDS, ending_kind
from backend.submission import (
    _extract_storyinit_metadata, _played_story, _review_window_closed, _stored_test_party,
)
from backend.runes import FITS as RUNE_FAMILIES, PLACES as RUNE_PLACES
from backend.test_characters import EQUIPMENT_MAX, equipment_for_story
from backend.twine_graph import (
    LAST_RESORT_PASSAGE, RETREAT_PASSAGE, build_story_graph, connected_scenes, step_allowed,
)

TEST_RUN_DAYS = 7
# The answers of Break the thread's questions (ARCHITECTURE.md "Break the
# thread"), shared with live runs once those have it.
BREAK_ANSWERS = ("walls", "dead_word", "torn_pages", "false_promise", "other")
BREAK_NOTE_MAX = 300
NO_TEST_PARTY = (
    "This story has no test party: add a TestCharacters scene to play it on the server "
    "(its author by resubmitting in the 7 days of grace, a reviewer with Save review)"
)
AUTHOR_TESTS_OVER = (
    "The 7 days of grace are over: the story waits for the reviewers, and only they play its test runs now"
)
_STATE_MAX = 64 * 1024
_LABEL_MAX = 300
_CHOICES_MAX = 100
_INPUTS_MAX = 50
_LEGEND_CHANGE_MAX = 100
_SEEN_MAX = 2000
# The scene names the menu offers to jump to: a story holds far fewer.
_JUMP_SCENES_MAX = 2000
# Setting a story variable (test runs): `$door`, `$quest.stage`; the platform's
# own values are never set here - the party ($char, $lead, $picked), the
# ending ($isEnding, set only by an ending scene) and the story's facts
# ($meta_..., from StoryInit).
_VARIABLE_PART = re.compile(r"[A-Za-z][A-Za-z0-9_]*\Z")
_VARIABLE_DEPTH = 5
_PLATFORM_VARIABLES = frozenset({"char", "lead", "picked", "isEnding"})
_NUMBER = re.compile(r"-?(?:\d+(?:\.\d+)?|\.\d+)\Z")
_VALUE_TEXT_MAX = 1000
_VARIABLES_SET_MAX = 50
# The menu's list of the story's variables: each value as text, cut here.
_VARIABLE_SHOWN_MAX = 200
_VARIABLES_SHOWN_MAX = 500
VALUE_FORMAT = 'A value is a number, true or false, or "text" in quotes'


class TestRunError(Exception):
    """A request that can't be carried out; `status_code` maps to HTTP."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class TestRunConflict(Exception):
    """The request was based on an older state of the run: `view` is the run now."""

    def __init__(self, view: dict):
        super().__init__("The test run has moved on")
        self.view = view


class EngineBusy(Exception):
    """engine-test didn't take the call, even when asked again: nothing changed."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _run_id(tester: str, owner: str, story_id: str) -> str:
    return f"{tester}:{owner}:{story_id}"


async def _may_test(tester: str, owner: str) -> None:
    if tester != owner and not await roles.is_reviewer(tester):
        raise TestRunError("Only the story's author and reviewers play its test runs", 403)


async def _may_start(tester: str, owner: str, review: dict) -> None:
    """Its author starts test runs only in the 7 days of grace, while they may
    still change the story; after them only the reviewers do (2026-12-19). A
    run begun in time plays on until it ends or is left alone."""
    if (
        tester == owner
        and _review_window_closed(review, datetime.now(timezone.utc))
        and not await roles.is_reviewer(tester)
    ):
        raise TestRunError(AUTHOR_TESTS_OVER, 403)


# ── The pinned story ───────────────────────────────────────────────────────

_GRAPHS: dict = {}
_GRAPHS_MAX = 256


def _pin(owner: str, story_id: str, review: dict) -> tuple:
    """(snapshot id, snapshot doc, graph) of the submission as Approve would paste it."""
    story_data = review.get("storyData") or {}
    passages = _played_story(review.get("passages") or [], story_data).passages
    digest = hashlib.sha256(
        json.dumps({"p": passages, "s": story_data}, sort_keys=True, default=str).encode()
    ).hexdigest()[:16]
    snapshot_id = f"test:{owner}:{story_id}:{digest}"
    graph = build_story_graph(passages, story_data)
    snapshot = {
        "source": "review",
        "storyAuthor": owner,
        "storyId": story_id,
        "name": review.get("name") or story_id,
        "storyData": story_data,
        "passages": passages,
        "graph": json.dumps(graph),
        "createdAt": _utc_now().isoformat(),
    }
    return snapshot_id, snapshot, graph


def _keep_graph(snapshot_id: str, graph: dict) -> None:
    if len(_GRAPHS) >= _GRAPHS_MAX:
        _GRAPHS.clear()
    _GRAPHS[snapshot_id] = graph


async def _graph(snapshot_id: str) -> dict:
    graph = _GRAPHS.get(snapshot_id)
    if graph is None:
        snapshot = await get_database().story_snapshots.find_one(
            {"_id": snapshot_id}, {"graph": 1, "passages": 1, "storyData": 1}
        )
        if not snapshot:
            raise TestRunError("The story version of this test run is missing: start again", 410)
        graph = json.loads(snapshot["graph"])
        if "checks" not in graph or "loots" not in graph:
            # Pinned before skill checks (2026-12-29) or loot (2026-12-31) were
            # rolled: read again from the pinned story, in memory only.
            graph = build_story_graph(snapshot.get("passages") or [], snapshot.get("storyData") or {})
        _keep_graph(snapshot_id, graph)
    return graph


def _story_loader(snapshot_id: str, snapshot: Optional[dict] = None):
    """The story for the engine, read only when the engine asks for it."""

    async def load() -> dict:
        doc = snapshot or await get_database().story_snapshots.find_one(
            {"_id": snapshot_id}, {"name": 1, "storyData": 1, "passages": 1}
        )
        if not doc:
            raise TestRunError("The story version of this test run is missing: start again", 410)
        return {"name": doc.get("name", ""), "storyData": doc.get("storyData", {}), "passages": doc.get("passages", [])}

    return load


# ── The party ──────────────────────────────────────────────────────────────

def _test_party(review: dict) -> List[dict]:
    """The run's own copy of the submission's test party: each hero with an
    id (test1, test2, ... as in the editor's Test) and its items as written.
    Only with its TestCharacters scene stored beside it (_stored_test_party)."""
    party = _stored_test_party(review)
    if not party:
        raise TestRunError(NO_TEST_PARTY, 422)
    return [
        {**hero, "id": f"test{number}", EQUIPMENT_FIELD: list(hero.get(EQUIPMENT_FIELD) or [])}
        for number, hero in enumerate(party, start=1)
    ]


def _can_act(hero: dict) -> bool:
    """A test hero can act while some Body is left: a body adventure (soul
    adventures, where the dead walk too, aren't built)."""
    return skill_checks.can_act(hero)


def _shown_party(party: List[dict]) -> List[dict]:
    """The party as a scene is shown with it: items with their lower tiers and families."""
    return [{**hero, EQUIPMENT_FIELD: equipment_for_story(hero.get(EQUIPMENT_FIELD) or [])} for hero in party]


def _engine_party(shown: List[dict]) -> List[dict]:
    """$char as the engine gets it: without the bound runes, which only checks read."""
    return [{name: value for name, value in hero.items() if name != "runes"} for hero in shown]


# ── Reading the engine's answer ────────────────────────────────────────────

def _image_url(owner: str, story_id: str):
    def url(name: str) -> str:
        return twine_images.public_url(owner, twine_images.STAGE_REVIEW, story_id, name)

    return url


def _text(value, limit: int = _LABEL_MAX) -> Optional[str]:
    return value if isinstance(value, str) and 0 < len(value) <= limit else None


def _choices(raw) -> Optional[List[dict]]:
    if not isinstance(raw, list) or len(raw) > _CHOICES_MAX:
        return None
    out = []
    for choice in raw:
        if isinstance(choice, dict) and _text(choice.get("label")):
            out.append({"label": choice["label"]})
        elif isinstance(choice, dict) and isinstance(choice.get("handle"), str) and choice["handle"][:1] == "h" \
                and choice["handle"][1:].isdigit() and len(choice["handle"]) <= 4:
            out.append({"handle": choice["handle"]})
        else:
            return None
    return out


def _inputs(raw) -> Optional[List[dict]]:
    if not isinstance(raw, list) or len(raw) > _INPUTS_MAX:
        return None
    out = []
    for item in raw:
        if not isinstance(item, dict):
            return None
        kind = item.get("kind")
        if kind == "radio":
            labels = item.get("labels")
            if not isinstance(labels, list) or not all(_text(x) for x in labels):
                return None
            out.append({"kind": kind, "labels": labels, "picked": _text(item.get("picked"))})
        elif kind == "checkbox":
            if not _text(item.get("label")):
                return None
            out.append({"kind": kind, "label": item["label"], "checked": item.get("checked") is True})
        elif kind in ("listbox", "cycle"):
            options = item.get("options")
            if not isinstance(options, list) or not all(_text(x) for x in options):
                return None
            out.append({"kind": kind, "options": options, "picked": _text(item.get("picked"))})
        else:
            return None
    return out


def _legend(raw, party: List[dict]) -> dict:
    """The answer's Legend changes for this party's heroes, whole numbers only."""
    heroes = {hero["id"] for hero in party}
    out = {}
    if not isinstance(raw, dict):
        return out
    for hero_id, changes in raw.items():
        if hero_id not in heroes or not isinstance(changes, dict):
            continue
        for field, delta in changes.items():
            if field in LEGEND_FIELDS and isinstance(delta, int) and not isinstance(delta, bool) \
                    and abs(delta) <= _LEGEND_CHANGE_MAX and delta:
                out.setdefault(hero_id, {})[field] = delta
    return out


def _key(text: str) -> str:
    """How check texts are compared: like the story check, case and spaces don't count."""
    return " ".join(text.split()).lower()


def _checks(raw, graph: dict, scene: Optional[str]) -> Optional[List[dict]]:
    """The skill checks the engine says the scene shows, as the tale page gets
    them: their text and who takes them, from the story check's reading (the
    graph), never from the engine. None when one isn't in that scene."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > _CHOICES_MAX:
        return None
    known = {_key(check["label"]): check for check in (graph.get("checks") or {}).get(scene, [])}
    out = []
    for item in raw:
        label = _text(item.get("label")) if isinstance(item, dict) else None
        check = known.get(_key(label)) if label else None
        if not check:
            return None
        out.append({"label": check["label"], "who": check["who"]})
    return out


def _loots(raw, graph: dict, scene: Optional[str]) -> Optional[List[dict]]:
    """The loot the engine says the scene shows, each place and level once. None
    when one isn't in that scene by the story check's reading (the graph)."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > _CHOICES_MAX:
        return None
    known = (graph.get("loots") or {}).get(scene, [])
    out: List[dict] = []
    for item in raw:
        if item not in known:
            return None
        if item not in out:
            out.append(item)
    return out


def _where(run: dict, **more) -> dict:
    """What a log line says about a run: the engine, the story version, the scene."""
    return {"engine": engine_client.TEST, "snapshot": run["snapshotId"], "scene": run["scene"]["name"], **more}


def _read(answer: dict, graph: dict, run: dict) -> Optional[dict]:
    """An `ok` answer as the run keeps it, or None when it can't be trusted.
    Both are logged when something was wrong: a healthy engine sends nothing
    the second cleaning removes, and nothing refused here."""
    scene = answer.get("scene")
    name = scene.get("name") if isinstance(scene, dict) else None
    to = name if isinstance(name, str) else None
    known = set(graph["links"]) | {LAST_RESORT_PASSAGE, RETREAT_PASSAGE}
    state = answer.get("state")
    choices = _choices(answer.get("choices"))
    inputs = _inputs(answer.get("inputs"))
    checks = _checks(answer.get("checks"), graph, name)
    loots = _loots(answer.get("loots"), graph, name)
    refused = (
        "a scene the story doesn't have" if name not in known
        else "no saved state, or one over 64 KB" if not isinstance(state, str) or len(state) > _STATE_MAX
        else "malformed choices" if choices is None
        else "malformed inputs" if inputs is None
        else "a skill check the scene doesn't have" if checks is None
        else "loot the scene doesn't have" if loots is None
        else None
    )
    findings = scene_html.Findings()
    if not refused:
        try:
            html = scene_html.clean(answer.get("html"), _image_url(run["owner"], run["storyId"]), findings)
        except scene_html.TooLarge:
            refused = "HTML over 256 KB"
    if refused:
        cloud_log.write("WARNING", "engine_answer_refused", f"The engine's answer was refused: {refused}",
                        **_where(run, to=to, reason=refused))
        return None
    if findings:
        cloud_log.write(
            "WARNING" if findings.unexpected else "INFO", "scene_cleaned_again",
            "The second cleaning removed what the engine's own cleaning should have" if findings.unexpected
            else "The two cleanings differ: the second removed what the engine keeps",
            **_where(run, to=to, removed=findings.count, unexpected=findings.unexpected,
                     differences=findings.differences),
        )
    tags = scene.get("tags") if isinstance(scene.get("tags"), list) else []
    return {
        "scene": {"name": name, "tags": [t for t in tags if isinstance(t, str)][:20]},
        "state": state,
        "engineVersion": str(answer.get("engineVersion") or ""),
        "view": {
            "html": html,
            "choices": choices,
            "inputs": inputs,
            "checks": checks,
            "allowRunAway": answer.get("allowRunAway") is True,
        },
        "ending": answer.get("ending") if isinstance(answer.get("ending"), str) else None,
        "legend": _legend(answer.get("legend"), run["party"]),
        "loots": loots,
    }


def _ending(graph: dict, scene: str, value: Optional[str]) -> Optional[dict]:
    """How the run ends at this scene, or None if it goes on: at LastResort,
    or at a dead end of the step graph with an ending the check accepted."""
    if scene == LAST_RESORT_PASSAGE:
        return {"kind": "lastresort", "value": "lastresort"}
    accepted = graph.get("endingValues", {}).get(scene)
    if scene in graph.get("endings", {}) and accepted:
        chosen = value if value in accepted else accepted[0]
        return {"kind": ending_kind(chosen) or "failure", "value": chosen}
    return None


# ── The run as the tester gets it ──────────────────────────────────────────

def _summary(run: dict, graph: Optional[dict]) -> dict:
    names = {hero["id"]: hero.get("name") or hero["id"] for hero in run["party"]}
    # The scenes of the main story, the Retreat story and LastResort; a loose
    # scene (only a jump gets there) counts neither as visited nor in the story.
    scenes = connected_scenes(graph) if graph else None
    seen = run.get("seen") or []
    return {
        "ending": run.get("ending"),
        "ranAway": run.get("ranAway", False),
        "legend": [
            {"heroId": hero_id, "name": names.get(hero_id, hero_id), "changes": changes}
            for hero_id, changes in (run.get("legend") or {}).items()
        ],
        "scenesSeen": len(seen if scenes is None else scenes.intersection(seen)),
        "scenesInStory": None if scenes is None else len(scenes),
        "problem": run.get("problem"),
        "jumped": run.get("jumped", False),
        "variablesSet": len(run.get("variablesSet") or []),
        # Everything found, the same things together.
        "loot": _shown_things(_together(run.get("finds") or [])),
        "lootPoints": _loot_points(run),
    }


def _jump_scenes(graph: dict) -> List[str]:
    """The scenes a tester may jump to: every scene a player can be shown (the
    step graph's: not StoryInit, TestCharacters or the other special passages),
    by name."""
    return sorted(graph["links"], key=str.casefold)[:_JUMP_SCENES_MAX]


async def _view(run: dict, *, with_story: bool = False) -> dict:
    """What the tale page shows. Testers also see the scene's name, and at the
    end what the run would have done."""
    graph = await _graph(run["snapshotId"]) if run.get("snapshotId") else None
    view = {
        "owner": run["owner"],
        "storyId": run["storyId"],
        "seq": run["seq"],
        "status": run["status"],
        "sceneName": run["scene"]["name"],
        **run["view"],
        "allowRunAway": run["status"] == "active" and run["view"].get("allowRunAway", False)
        and graph is not None and step_allowed(graph, run["scene"]["name"], RETREAT_PASSAGE),
        "leadId": run["leadId"],
        # The lead the scene was shown with: its lead's checks act with them, and a
        # pick check starts with them.
        "shownLeadId": run.get("shownLeadId") or run["leadId"],
        "party": [
            {"id": hero["id"], "name": hero.get("name") or hero["id"], EQUIPMENT_FIELD: hero.get(EQUIPMENT_FIELD, []),
             "runes": hero.get("runes", []), "fallen": not _can_act(hero)}
            for hero in run["party"]
        ],
        "checks": run["view"].get("checks") or [],
        # The last skill check's result, shown with the scene it led to (or
        # with the scene it was taken in, while a new lead is needed or after
        # the party fell); for testers with its odds and roll.
        "checkResult": run.get("checkResult"),
        "needLead": bool(run.get("pending")) and run["status"] == "active",
        # What the scene shown now gave the first time the run got here, one entry
        # for each <<loot>>; for testers with its place, level and the points left.
        "found": [{**find, "things": _shown_things(find["things"])} for find in run.get("found") or []],
        "lootPoints": _loot_points(run),
        "summary": _summary(run, graph) if run["status"] == "ended" else None,
        # What the tester set in this run, as written.
        "variablesSet": run.get("variablesSet") or [],
        # The story's variables, the latest changed first, for the menu's list.
        "variables": _variables_list(run),
    }
    review = await get_database().twine_review.find_one(
        {"address": run["owner"], "storyId": run["storyId"]},
        {"submittedAt": 1, "editedAt": 1, "lastUpdate": 1, **({"metadata": 1, "tags": 1, "sceneCount": 1} if with_story else {})},
    )
    view["resubmitted"] = bool(review) and _submitted_at(review) != run.get("submittedAt")
    if with_story:
        # The story's public details for the menu, as the Library's card shows
        # them: StoryInit's public metadata (never privateMeta), the genres and
        # the scene count, as the submission has them now.
        view["story"] = {
            "metadata": (review or {}).get("metadata") or {},
            "tags": (review or {}).get("tags") or [],
            "sceneCount": (review or {}).get("sceneCount"),
        }
        snapshot = await get_database().story_snapshots.find_one(
            {"_id": run["snapshotId"]}, {"name": 1, "storyData.stylesheet": 1}
        )
        view["title"] = (snapshot or {}).get("name", "")
        # The menu's jump field suggests these, and takes only these.
        view["scenes"] = _jump_scenes(graph) if graph else []
        view["stylesheet"] = ((snapshot or {}).get("storyData") or {}).get("stylesheet", "")
        # The story's picture folder: the tale page's frame loads pictures only from here.
        view["imageBase"] = _image_url(run["owner"], run["storyId"])("")
    return view


def _submitted_at(review: dict) -> str:
    """When the submission got the version it has now: its author's last
    submit, or a reviewer's change since."""
    return str(review.get("editedAt") or review.get("submittedAt") or review.get("lastUpdate") or "")


async def _load_run(tester: str, owner: str, story_id: str) -> dict:
    run = await get_database().test_runs.find_one({"_id": _run_id(tester, owner, story_id)})
    if not run:
        raise TestRunError("No test run of this story yet", 404)
    return _left_alone(run)


def _untouched(run: dict) -> bool:
    return datetime.fromisoformat(run["updatedAt"]) <= _utc_now() - timedelta(days=TEST_RUN_DAYS)


def _left_alone(run: dict) -> dict:
    """A run left alone for TEST_RUN_DAYS counts as ended, abandoned. Nothing
    is written: reading a run never changes it, and Start again replaces it."""
    if run["status"] == "active" and _untouched(run):
        return {**run, "status": "ended", "ending": {"kind": "abandoned", "value": None}}
    return run


# ── Engine calls ───────────────────────────────────────────────────────────

def _cookies(run: dict) -> dict:
    return {name: value for name, value in run.get("cookies") or []}


def _frame_body(run: dict, now_party: List[dict]) -> dict:
    return {
        "snapshot": {"id": run["snapshotId"]},
        "frame": {"state": run["state"], "engineVersion": run["engineVersion"]},
        "party": {"shown": _engine_party(run["shown"]), "now": _engine_party(now_party),
                  "leadId": run["leadId"], "pickedId": run["leadId"]},
        "run": run["token"],
    }


async def _last_resort(run: dict, graph: dict, problem: dict) -> dict:
    """The engine failed: the frame goes to LastResort, and the run ends there.
    `problem` (the engine's status and, for testers, its message) goes into
    the summary."""
    cloud_log.write("INFO", "test_run_last_resort", f"A test run went to LastResort: {problem['status']}",
                    **_where(run, status=problem["status"]))
    now_party = _shown_party(run["party"])
    body = {**_frame_body(run, now_party), "move": {"to": LAST_RESORT_PASSAGE}}
    reply = await engine_client.call(
        engine_client.TEST, "move", body, cookies=_cookies(run), story=_story_loader(run["snapshotId"])
    )
    read = _read(reply.answer, graph, run) if reply.status == "ok" else None
    update = {
        "status": "ended",
        "ending": {"kind": "lastresort", "value": "lastresort"},
        "problem": problem,
        "cookies": sorted(reply.cookies.items()),
        "found": [],
    }
    if read and read["scene"]["name"] == LAST_RESORT_PASSAGE:
        update.update(scene=read["scene"], state=read["state"], view=read["view"], shown=now_party,
                      **_variable_changes(run, read["state"]))
    else:
        update["view"] = {"html": "", "choices": [], "inputs": [], "checks": [], "allowRunAway": False}
    return update


def _problem(reply: engine_client.EngineAnswer) -> dict:
    message = (reply.answer or {}).get("message")
    return {"status": reply.status, "message": message[:500] if isinstance(message, str) else None}


async def _save_run(run: dict, update: dict, *, step: bool = True) -> dict:
    """The run moved: written only if nobody moved it meanwhile."""
    update = {**update, "updatedAt": _utc_now().isoformat()}
    changes = {"$set": update}
    if step:
        changes["$inc"] = {"seq": 1}
    db = get_database()
    result = await db.test_runs.update_one(
        {"_id": run["_id"], "seq": run["seq"], "token": run["token"], "status": "active"}, changes
    )
    current = await db.test_runs.find_one({"_id": run["_id"]})
    if not result.modified_count:
        raise TestRunConflict(await _view(current) if current else {})
    return current


def _seen(run: dict, scene: str) -> List[str]:
    seen = list(run.get("seen") or [])
    if scene not in seen and len(seen) < _SEEN_MAX:
        seen.append(scene)
    return seen


def _add_legend(total: dict, changes: dict) -> dict:
    total = {hero: dict(fields) for hero, fields in (total or {}).items()}
    for hero, fields in changes.items():
        for field, delta in fields.items():
            total.setdefault(hero, {})[field] = total.get(hero, {}).get(field, 0) + delta
    return total


def _moved(run: dict, read: dict, graph: dict, now_party: List[dict], cookies: dict, **extra) -> dict:
    """The update for a run that reached a new scene (or stayed in its scene)."""
    name = read["scene"]["name"]
    update = {
        "scene": read["scene"],
        "state": read["state"],
        "engineVersion": read["engineVersion"],
        "view": read["view"],
        "shown": now_party,
        "cookies": sorted(cookies.items()),
        "seen": _seen(run, name),
        "legend": _add_legend(run.get("legend"), read["legend"]),
        # Who leads in the scene as shown: its lead's checks act with them, even
        # when the menu has named another lead since (from the next scene on).
        "shownLeadId": run["leadId"],
        "checkResult": None,
        "pending": None,
        **_variable_changes(run, read["state"]),
        **extra,
    }
    ending = _ending(graph, name, read["ending"])
    if ending:
        update.update(status="ended", ending=ending)
    update.update(_search(run, name, read["loots"], ending))
    return update


# ── Loot ───────────────────────────────────────────────────────────────────

def _search(run: dict, scene: str, loots: List[dict], ending: Optional[dict]) -> dict:
    """The scene's loot (ARCHITECTURE.md "Loot"), rolled the first time the run
    gets to it: each place and level of a scene gives once per run. A find
    drops in full while any of the run's loot points are left, the next few hold
    only some coins (loot.leftover) and later ones nothing; epic only in a
    success ending, once per run, on top of the points.
    The steps are those of a player's first run of the story. What a hero can
    use goes to the lead's items and counts from the next scene on."""
    looted = list(run.get("looted") or [])
    points, epics, leftovers = (run.get(count) or 0 for count in ("lootPoints", "epics", "leftovers"))
    tier = run.get("tier") or 1
    found: List[dict] = []
    for item in [] if ending and ending["kind"] == "lastresort" else loots:
        key = f"{scene}:{item['place']}:{item['level']}"
        epic = item["level"] == loot.EPIC
        if key in looted or (epic and (epics or not ending or ending["kind"] != "success")):
            continue
        looted.append(key)
        spent = not epic and points >= loot.POINTS_PER_RUN
        step = loot.epic_step(epics) if epic else loot.step_at(points)
        if not spent:
            things = loot.find(item["place"], item["level"], tier, step)
        else:
            things = loot.leftover(tier, step) if leftovers < loot.LEFTOVERS_PER_RUN else []
            leftovers += 1
        if epic:
            epics += 1
        elif not spent:
            points += loot.LEVELS[item["level"]]["points"]
        found.append({**item, "things": things, "spent": spent})
    if not found:
        return {"found": []}
    cloud_log.write("INFO", "test_run_loot", "A test run found loot", **_where(
        run, to=scene, loot=[f"{find['place']} {find['level']}" for find in found], lootPoints=points))
    things = [thing for find in found for thing in find["things"]]
    return {
        "found": found, "looted": looted, "lootPoints": points, "epics": epics, "leftovers": leftovers,
        "finds": _together((run.get("finds") or []) + things),
        "party": _carried(run["party"], run["leadId"], things),
    }


def _carried(party: List[dict], lead_id: str, things: List[dict]) -> List[dict]:
    """The party with what was found among the lead's items (the first hero who
    can act, when the lead can't), as far as a test hero can carry it: no raws,
    coins and clockwork bits, which no story asks for, and nothing broken."""
    useful = [
        thing["id"] for thing in things
        if thing.get("condition") != "broken" and thing["family"] not in (loot.COIN, loot.BITS)
        and "raw_resource" not in items_catalog.ITEM_FAMILIES_BY_ID[thing["family"]].kind
    ]
    able = [hero["id"] for hero in party if _can_act(hero)]
    if not useful or not able:
        return party
    carrier = lead_id if lead_id in able else able[0]
    out = []
    for hero in party:
        if hero["id"] == carrier:
            items = list(hero.get(EQUIPMENT_FIELD) or [])
            items += [item for item in dict.fromkeys(useful) if item not in items]
            hero = {**hero, EQUIPMENT_FIELD: items[:EQUIPMENT_MAX]}
        out.append(hero)
    return out


def _together(things: List[dict]) -> List[dict]:
    """The same things (id and condition) as one, in the order they were found."""
    out: dict = {}
    for thing in things:
        key = (thing["id"], thing.get("condition"))
        out[key] = {**thing, "amount": thing["amount"] + out.get(key, {"amount": 0})["amount"]}
    return list(out.values())


def _shown_things(things: List[dict]) -> List[dict]:
    """Things as the tale page shows them, with their name and picture."""
    out = []
    for thing in things:
        entry = items_catalog.ITEM_CATALOG_ENTRIES_BY_ID.get(thing["id"])
        if entry:
            out.append({"id": thing["id"], "name": entry.name, "icon": entry.icon, "tier": thing["tier"],
                        "amount": thing["amount"], "condition": thing.get("condition")})
    return out


def _loot_points(run: dict) -> dict:
    return {"used": min(run.get("lootPoints") or 0, loot.POINTS_PER_RUN), "of": loot.POINTS_PER_RUN}


# ── Starting ───────────────────────────────────────────────────────────────

def _tier(passages: list) -> int:
    """The story's tier ($meta_adventureTier, 1 to 6 by the submit check)."""
    value = _extract_storyinit_metadata(passages, ["meta_adventureTier"]).get("meta_adventureTier")
    try:
        return min(6, max(1, int(str(value).strip().strip('"'))))
    except (TypeError, ValueError):
        return 1


async def _release_copy(snapshot_id: str, run_id: str) -> None:
    """This run no longer plays that copy of the story: it goes once no other
    does. Called inside the transaction that ends or replaces the run."""
    copies = get_database().story_snapshots
    copy = await copies.find_one({"_id": snapshot_id}, {"runs": 1})
    if copy is None:
        return
    if [other for other in copy.get("runs") or [] if other != run_id]:
        await copies.update_one({"_id": snapshot_id}, {"$pull": {"runs": run_id}})
    else:
        await copies.delete_one({"_id": snapshot_id})


@transactional
async def _store_start(snapshot_id: str, snapshot: dict, run: dict) -> bool:
    db = get_database()
    replaced = await db.test_runs.find_one({"_id": run["_id"]}, {"snapshotId": 1})
    if replaced and replaced["snapshotId"] != snapshot_id:
        await _release_copy(replaced["snapshotId"], run["_id"])
    await db.story_snapshots.update_one(
        {"_id": snapshot_id}, {"$setOnInsert": snapshot, "$addToSet": {"runs": run["_id"]}}, upsert=True
    )
    await db.test_runs.replace_one({"_id": run["_id"]}, run, upsert=True)
    return True


async def start(tester: str, owner: str, story_id: str) -> dict:
    """Start a test run of a submitted story, or start again: a running test
    run of the same story by the same tester is replaced."""
    await _may_test(tester, owner)
    review = await get_database().twine_review.find_one(
        {"address": owner, "storyId": story_id, "status": "submitted"},
        {"name": 1, "storyData": 1, "passages": 1, "testCharacters": 1, "testCharactersScene": 1,
         "submittedAt": 1, "editedAt": 1, "lastUpdate": 1, "status": 1},
    )
    if not review:
        raise TestRunError("This story isn't waiting for review", 404)
    await _may_start(tester, owner, review)
    party = _test_party(review)
    snapshot_id, snapshot, graph = _pin(owner, story_id, review)
    tier = _tier(snapshot["passages"])
    if not graph["start"]:
        raise TestRunError("The story has no start scene", 422)
    _keep_graph(snapshot_id, graph)

    token = secrets.token_urlsafe(16)
    now_party = _shown_party(party)
    body = {
        "snapshot": {"id": snapshot_id},
        "party": {"now": _engine_party(now_party), "leadId": party[0]["id"], "pickedId": party[0]["id"]},
        "run": token,
    }
    reply = await engine_client.call(
        engine_client.TEST, "start", body, story=_story_loader(snapshot_id, snapshot)
    )
    if reply.status in ("busy", "no_answer"):
        raise EngineBusy()
    run = {
        "_id": _run_id(tester, owner, story_id),
        "tester": tester,
        "owner": owner,
        "storyId": story_id,
        "snapshotId": snapshot_id,
        "submittedAt": _submitted_at(review),
        "token": token,
        "status": "active",
        "seq": 0,
        "party": party,
        "leadId": party[0]["id"],
        "tier": tier,
        "deeds": [],
        "looted": [],
        "lootPoints": 0,
        "epics": 0,
        "leftovers": 0,
        "found": [],
        "finds": [],
        "checkResult": None,
        "pending": None,
        "scene": {"name": graph["start"], "tags": []},
        "state": "",
        "engineVersion": "",
        "view": {"html": "", "choices": [], "inputs": [], "checks": [], "allowRunAway": False},
        "shown": now_party,
        "cookies": sorted(reply.cookies.items()),
        "seen": [],
        "legend": {},
        "ranAway": False,
        "ending": None,
        "problem": None,
        "createdAt": _utc_now().isoformat(),
        "updatedAt": _utc_now().isoformat(),
    }
    read = _read(reply.answer, graph, run) if reply.status == "ok" else None
    if read and read["scene"]["name"] == graph["start"]:
        run.update(_moved(run, read, graph, now_party, reply.cookies))
    else:
        # It never got going: the story's own LastResort can't be reached
        # without a first state, so the run ends with the engine's problem.
        run.update(
            status="ended",
            ending={"kind": "lastresort", "value": "lastresort"},
            problem=_problem(reply) if reply.status != "ok" else {"status": "bad_answer", "message": None},
        )
    await _store_start(snapshot_id, snapshot, run)
    return await _view(run, with_story=True)


async def view(tester: str, owner: str, story_id: str) -> dict:
    """The run as it is: a reload lands on the same scene."""
    await _may_test(tester, owner)
    return await _view(await _load_run(tester, owner, story_id), with_story=True)


# ── Clicking ───────────────────────────────────────────────────────────────

def _offered(run: dict, choice: dict, picks: List[str]) -> bool:
    offered = run["view"].get("choices") or []
    if "label" in choice:
        ok = any(c.get("label") == choice["label"] for c in offered)
    else:
        ok = any(c.get("handle") == choice.get("handle") for c in offered)
    texts = set()
    for item in run["view"].get("inputs") or []:
        texts.update(item.get("labels") or [])
        texts.update(item.get("options") or [])
        if item.get("label"):
            texts.add(item["label"])
    return ok and all(pick in texts for pick in picks)


async def _active(tester: str, owner: str, story_id: str, seq: int) -> dict:
    run = await _load_run(tester, owner, story_id)
    if run["status"] != "active" or run["seq"] != seq:
        raise TestRunConflict(await _view(run))
    return run


async def step(tester: str, owner: str, story_id: str, seq: int, choice: dict, picks: List[str]) -> dict:
    """The tester clicked a choice of the scene (picks: the texts picked in its
    inputs). A stale or repeated click gets the run as it is now."""
    await _may_test(tester, owner)
    run = await _active(tester, owner, story_id, seq)
    if not _offered(run, choice, picks):
        raise TestRunConflict(await _view(run))
    graph = await _graph(run["snapshotId"])
    now_party = _shown_party(run["party"])
    body = {**_frame_body(run, now_party), "choice": choice, "picks": picks}
    reply = await engine_client.call(
        engine_client.TEST, "step", body, cookies=_cookies(run), story=_story_loader(run["snapshotId"])
    )
    if reply.status in ("busy", "no_answer"):
        raise EngineBusy()
    if reply.status == "refused":
        # The label wasn't in the scene as the engine showed it again: nothing
        # ran, and the tester gets that scene.
        read = _read(reply.answer, graph, run)
        if read and read["scene"]["name"] == run["scene"]["name"]:
            await _save_run(run, {"view": read["view"], "cookies": sorted(reply.cookies.items())})
        raise TestRunConflict(await _view(await _load_run(tester, owner, story_id)))
    read = _read(reply.answer, graph, run) if reply.status == "ok" else None
    here = run["scene"]["name"]
    if read and (read["scene"]["name"] == here or step_allowed(graph, here, read["scene"]["name"])):
        update = _moved(run, read, graph, now_party, reply.cookies)
    else:
        if read:
            cloud_log.write("WARNING", "engine_answer_refused",
                            "The engine's answer was refused: a step the story's graph doesn't allow",
                            **_where(run, to=read["scene"]["name"], reason="a step the graph doesn't allow"))
        problem = _problem(reply) if reply.status != "ok" else {
            "status": "step_refused",
            "message": f"the engine moved from {here} to {(read or {}).get('scene', {}).get('name')}",
        }
        update = await _last_resort(run, graph, problem)
    return await _view(await _save_run(run, update))


async def run_away(tester: str, owner: str, story_id: str, seq: int) -> dict:
    """Run away: the frame moves to the story's Retreat, where the scene allows it."""
    await _may_test(tester, owner)
    run = await _active(tester, owner, story_id, seq)
    graph = await _graph(run["snapshotId"])
    if not run["view"].get("allowRunAway") or not step_allowed(graph, run["scene"]["name"], RETREAT_PASSAGE):
        raise TestRunError("There is no running away from this scene", 409)
    now_party = _shown_party(run["party"])
    body = {**_frame_body(run, now_party), "move": {"to": RETREAT_PASSAGE}}
    reply = await engine_client.call(
        engine_client.TEST, "move", body, cookies=_cookies(run), story=_story_loader(run["snapshotId"])
    )
    if reply.status in ("busy", "no_answer"):
        raise EngineBusy()
    read = _read(reply.answer, graph, run) if reply.status == "ok" else None
    if read and read["scene"]["name"] == RETREAT_PASSAGE:
        update = _moved(run, read, graph, now_party, reply.cookies, ranAway=True)
    else:
        update = await _last_resort(run, graph, _problem(reply) if reply.status != "ok" else {
            "status": "step_refused", "message": "the engine didn't move to Retreat"})
    return await _view(await _save_run(run, update))


async def jump(tester: str, owner: str, story_id: str, seq: int, scene: str) -> dict:
    """Jump (2026-12-20, test runs only, to test a large story part by part):
    the frame goes to any scene a player can be shown. The story's variables
    stay as they are, so the tester jumps first to the scenes that set what
    later ones need. A jump the scene can't take - most often a variable it
    needs isn't set yet - changes nothing: the run stays where it was, and the
    tester gets the engine's message. The run is marked as jumped: its scenes
    and Legend changes are no path a player can take. A jump to an ending
    scene ends the run there."""
    await _may_test(tester, owner)
    run = await _active(tester, owner, story_id, seq)
    if run.get("pending"):
        raise TestRunError("Pick the new lead first", 409)
    graph = await _graph(run["snapshotId"])
    if scene not in graph["links"]:
        raise TestRunError(f"There is no scene '{scene[:100]}' to jump to", 422)
    now_party = _shown_party(run["party"])
    body = {**_frame_body(run, now_party), "move": {"to": scene}}
    reply = await engine_client.call(
        engine_client.TEST, "move", body, cookies=_cookies(run), story=_story_loader(run["snapshotId"])
    )
    if reply.status in ("busy", "no_answer"):
        raise EngineBusy()
    read = _read(reply.answer, graph, run) if reply.status == "ok" else None
    if not read or read["scene"]["name"] != scene:
        problem = _problem(reply) if reply.status != "ok" else {"status": "bad_answer", "message": None}
        said = f": {problem['message']}" if problem["message"] else ""
        raise TestRunError(
            f"The jump to '{scene}' didn't work ({problem['status']}{said}). The run stays where it was.", 422
        )
    return await _view(await _save_run(run, _moved(run, read, graph, now_party, reply.cookies, jumped=True)))


# ── Skill checks ───────────────────────────────────────────────────────────

def _with_charm(hero: dict) -> dict:
    """The hero as a check reads them: a test hero has a list of items and no
    places on the body, so the best hunter's charm in it is the one at the neck."""
    charms = [item for item in hero.get(EQUIPMENT_FIELD) or [] if item.rpartition("_")[0] == skill_checks.CHARM_FAMILY]
    return {**hero, "charm": max(charms, default=None)}


def _check_result(check: dict, outcome, takers: List[dict], names: dict, deeds_counted: dict) -> dict:
    """What the tale page shows of a check: who tried, what each lost and
    gained, who fell; the odds and the roll (1 to 100: at or under the odds
    passes) for the Show odds switch."""
    heroes = []
    for hero in takers:
        result = outcome.heroes[hero["id"]]
        heroes.append({
            "id": hero["id"],
            "name": names.get(hero["id"], hero["id"]),
            "lost": {skill_checks.STORY_NAMES[a]: n for a, n in result.harm.items()},
            "legend": deeds_counted.get(hero["id"], {}),
            "died": result.died,
            "lostSoul": result.lost_soul,
        })
    return {
        "label": check["label"],
        "level": check["level"],
        "who": check["who"],
        "passed": outcome.passed,
        "odds": outcome.odds,
        "roll": outcome.roll + 1,
        "heroes": heroes,
    }


async def check(tester: str, owner: str, story_id: str, seq: int, label: str, hero_id: Optional[str]) -> dict:
    """The tester took a skill check of the scene (`hero_id`: who tries a
    `pick` check). Rolled here with the test heroes as the scene showed them;
    the harm stays on the run's copy of the party, a deed's Legend counts once
    per hero and skill. Then the engine enters the success or the failure
    scene, as the story check read it - unless the lead fell (the run waits
    for a new lead, `choose_lead`) or nobody who can act is left (the run ends
    as fallen, and the failure scene never plays)."""
    await _may_test(tester, owner)
    run = await _active(tester, owner, story_id, seq)
    if run.get("pending") or not any(_key(c["label"]) == _key(label) for c in run["view"].get("checks") or []):
        raise TestRunConflict(await _view(run))
    graph = await _graph(run["snapshotId"])
    here = run["scene"]["name"]
    found = next((c for c in (graph.get("checks") or {}).get(here, []) if _key(c["label"]) == _key(label)), None)
    if not found:
        raise TestRunConflict(await _view(run))

    shown = {hero["id"]: hero for hero in run["shown"]}
    able = [hero for hero in run["party"] if _can_act(hero) and hero["id"] in shown]
    if found["who"] == "party":
        takers = able
    elif found["who"] == "pick":
        takers = [hero for hero in able if hero["id"] == hero_id]
        if not takers:
            raise TestRunError("Pick a hero of the party who can act", 422)
    else:
        lead_id = run.get("shownLeadId") or run["leadId"]
        takers = [hero for hero in able if hero["id"] == lead_id] or able[:1]
    if not takers:
        raise TestRunConflict(await _view(run))

    outcome = skill_checks.take_together(
        found["skill"], found["level"], run.get("tier") or 1, [_with_charm(shown[hero["id"]]) for hero in takers]
    )
    party = [dict(hero) for hero in run["party"]]
    by_id = {hero["id"]: hero for hero in party}
    deeds = list(run.get("deeds") or [])
    counted: dict = {}
    for hero_id_, result in outcome.heroes.items():
        hero = by_id[hero_id_]
        for short, points in result.harm.items():
            name = skill_checks.STORY_NAMES[short]
            hero[name] = max(0, hero.get(name, 0) - points)
        deed = f"{hero_id_}:{found['skill']}"
        if result.legend and deed not in deeds:
            deeds.append(deed)
            counted[hero_id_] = dict(result.legend)
    names = {hero["id"]: hero.get("name") or hero["id"] for hero in party}
    result = _check_result(found, outcome, takers, names, counted)
    legend = _add_legend(run.get("legend"), counted)
    cloud_log.write("INFO", "test_run_check", "A test run took a skill check",
                    **_where(run, skill=found["skill"], level=found["level"], who=found["who"],
                             passed=outcome.passed, odds=outcome.odds))
    to = found["pass"] if outcome.passed else found["fail"]
    after = {"party": party, "deeds": deeds, "legend": legend, "checkResult": result, "found": []}
    still = [hero for hero in party if _can_act(hero)]
    waiting = {**run["view"], "choices": [], "inputs": [], "checks": [], "allowRunAway": False}
    if not still:
        update = {**after, "status": "ended", "ending": {"kind": "fallen", "value": "fallen"}, "view": waiting,
                  "pending": None}
    elif not _can_act(by_id[run["leadId"]]):
        update = {**after, "view": waiting, "pending": {"to": to}}
    else:
        update = await _enter(run, graph, to, party, run["leadId"], after)
    return await _view(await _save_run(run, update))


async def _enter(run: dict, graph: dict, to: str, party: List[dict], lead_id: str, after: dict) -> dict:
    """The engine enters the scene a check decided, with the party as it is now."""
    here = run["scene"]["name"]
    moving = {**run, **after, "leadId": lead_id}
    now_party = _shown_party(party)
    body = {**_frame_body(moving, now_party), "move": {"to": to}}
    reply = await engine_client.call(
        engine_client.TEST, "move", body, cookies=_cookies(run), story=_story_loader(run["snapshotId"])
    )
    if reply.status in ("busy", "no_answer"):
        raise EngineBusy()
    read = _read(reply.answer, graph, moving) if reply.status == "ok" else None
    if read and read["scene"]["name"] == to and step_allowed(graph, here, to):
        return _moved(moving, read, graph, now_party, reply.cookies,
                      party=party, deeds=after["deeds"], leadId=lead_id, checkResult=after["checkResult"])
    problem = _problem(reply) if reply.status != "ok" else {
        "status": "step_refused", "message": f"the engine didn't move from {here} to {to}"}
    return {**after, "leadId": lead_id, "pending": None, **await _last_resort(moving, graph, problem)}


async def choose_lead(tester: str, owner: str, story_id: str, seq: int, hero_id: str) -> dict:
    """The lead fell in a check: the tester names a new lead from those who can
    act, and the engine enters the scene the check decided, with them as $lead."""
    await _may_test(tester, owner)
    run = await _active(tester, owner, story_id, seq)
    if not run.get("pending"):
        raise TestRunConflict(await _view(run))
    hero = next((h for h in run["party"] if h["id"] == hero_id), None)
    if hero is None or not _can_act(hero):
        raise TestRunError("Pick a hero of the party who can act", 422)
    graph = await _graph(run["snapshotId"])
    after = {"party": run["party"], "deeds": run.get("deeds") or [], "legend": run.get("legend") or {},
             "checkResult": run.get("checkResult")}
    update = await _enter(run, graph, run["pending"]["to"], run["party"], hero_id, after)
    return await _view(await _save_run(run, update))


# ── The menu: the lead, the test heroes' items ─────────────────────────────

async def set_lead(tester: str, owner: str, story_id: str, hero_id: str) -> dict:
    """A new lead, from the next scene on."""
    await _may_test(tester, owner)
    run = await _load_run(tester, owner, story_id)
    if run["status"] != "active":
        raise TestRunConflict(await _view(run))
    hero = next((h for h in run["party"] if h["id"] == hero_id), None)
    if hero is None:
        raise TestRunError("No such hero in the test party", 404)
    if not _can_act(hero):
        raise TestRunError(f"{hero.get('name') or hero_id} has fallen and can't lead", 409)
    if run.get("pending"):
        raise TestRunConflict(await _view(run))
    return await _view(await _save_run(run, {"leadId": hero_id}, step=False))


def _rune_family(rune: str) -> str:
    return rune.rpartition("_")[0]


async def change_equipment(
    tester: str, owner: str, story_id: str, hero_id: str, add: Optional[str] = None, remove: Optional[str] = None,
    rune: bool = False,
) -> dict:
    """Add an item to a test hero or take one away, from the next scene on:
    an item id with its tier, as the TestCharacters list takes them (rope_2).
    `rune`: a rune bound to the soul, not an item carried (rune_mind_3) - one of
    each type as for a real hero, but the Soul needed for it isn't counted: it
    is there to be tried. Only the run's own copy of the party changes, never
    the submitted story."""
    await _may_test(tester, owner)
    if (add is None) == (remove is None):
        raise TestRunError("Add one item or remove one", 422)
    run = await _load_run(tester, owner, story_id)
    if run["status"] != "active":
        raise TestRunConflict(await _view(run))
    party = [dict(hero) for hero in run["party"]]
    hero = next((h for h in party if h["id"] == hero_id), None)
    if hero is None:
        raise TestRunError("No such hero in the test party", 404)
    field = "runes" if rune else EQUIPMENT_FIELD
    items = list(hero.get(field) or [])
    if add is not None and rune:
        if add not in ITEM_IDS or _rune_family(add) not in RUNE_FAMILIES:
            raise TestRunError(f"Not a rune in the game: {add} (a rune's id with its tier, like rune_mind_3)", 422)
        if _rune_family(add) in {_rune_family(item) for item in items}:
            raise TestRunError("A soul holds only one rune of each type, whatever the tier", 422)
        if len(items) >= len(RUNE_PLACES):
            raise TestRunError(f"A soul holds at most {len(RUNE_PLACES)} runes", 422)
        items.append(add)
    elif add is not None:
        if add not in ITEM_IDS:
            raise TestRunError(f"Not an item in the game: {add} (an item id with its tier, like rope_1)", 422)
        if len(items) >= EQUIPMENT_MAX:
            raise TestRunError(f"A test hero carries at most {EQUIPMENT_MAX} items", 422)
        items.append(add)
    else:
        if remove not in items:
            raise TestRunError(f"{hero.get('name') or hero_id} doesn't {'hold' if rune else 'carry'} {remove}", 404)
        items.remove(remove)
    hero[field] = items
    return await _view(await _save_run(run, {"party": party}, step=False))


def _active_variables(state) -> dict:
    """The story's variables in a saved state ({} when there are none)."""
    try:
        saved = json.loads(state) if state else None
    except ValueError:
        saved = None
    active = saved.get("active") if isinstance(saved, dict) else None
    return active if isinstance(active, dict) else {}


def _shown_variable(name: str) -> bool:
    """Whether the menu lists it: the story's own, not the platform's values."""
    return name not in _PLATFORM_VARIABLES and not name.startswith("meta_")


def _variable_changes(run: dict, state: str, mine: Optional[str] = None) -> dict:
    """The menu's order of the story's variables after a move to `state`: those
    it set or changed first, in the order the story set them (at the start,
    StoryInit's), then the rest as before. `mine`: the one the tester just set,
    which stays bold until the story changes it."""
    before = _active_variables(run.get("state"))
    after = _active_variables(state)
    changed = [name for name, value in after.items() if name not in before or before[name] != value]
    if mine:
        changed = [mine]
    order = changed + [name for name in run.get("varOrder") or [] if name in after and name not in changed]
    order += [name for name in after if name not in order]
    kept = [name for name in run.get("varMine") or [] if name in after and name not in changed]
    return {"varOrder": order, "varChanged": changed, "varMine": ([mine] if mine else []) + kept}


def _variables_list(run: dict) -> List[dict]:
    """The story's variables as the menu lists them, the latest changed first."""
    active = _active_variables(run.get("state"))
    order = [name for name in run.get("varOrder") or [] if name in active]
    order += [name for name in active if name not in order]
    changed = set(run.get("varChanged") or [])
    mine = set(run.get("varMine") or [])
    listed = []
    for name in order:
        if not _shown_variable(name):
            continue
        value = active[name]
        text = json.dumps(value, ensure_ascii=False, separators=(", ", ": "))
        if len(text) > _VARIABLE_SHOWN_MAX:
            text = text[:_VARIABLE_SHOWN_MAX - 1] + "…"
        listed.append({
            "name": f"${name}", "value": text, "changed": name in changed, "mine": name in mine,
            # Only these the menu's fields can set again as they are.
            "plain": isinstance(value, (str, bool, int, float)),
        })
        if len(listed) >= _VARIABLES_SHOWN_MAX:
            break
    return listed


def _variable_path(name: str) -> List[str]:
    """`$door` or `$quest.stage` as its parts, or a TestRunError."""
    text = name.strip()
    text = text[1:] if text.startswith("$") else text
    parts = text.split(".")
    if text.startswith("_"):
        raise TestRunError("Only story variables ($name): a temporary one (_name) lives only in its scene", 422)
    if not text or len(text) > 100 or len(parts) > _VARIABLE_DEPTH or \
            not all(_VARIABLE_PART.match(part) for part in parts):
        raise TestRunError("A variable's name is like $door or $quest.stage: letters, digits and _", 422)
    if parts[0] in _PLATFORM_VARIABLES or parts[0].startswith("meta_"):
        raise TestRunError(f"${parts[0]} is the platform's: it isn't set here", 422)
    return parts


def _variable_value(text: str):
    """A number, true or false, or text in quotes (\"open\" or 'open'), or a TestRunError."""
    text = text.strip()
    if text in ("true", "false"):
        return text == "true"
    if _NUMBER.match(text) and len(text) <= 20:
        return float(text) if "." in text else int(text)
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        inner = text[1:-1]
        if len(inner) > _VALUE_TEXT_MAX:
            raise TestRunError(f"A text holds at most {_VALUE_TEXT_MAX} characters", 422)
        return inner
    raise TestRunError(VALUE_FORMAT, 422)


async def set_variable(tester: str, owner: str, story_id: str, name: str, value: str) -> dict:
    """Set a story variable (2026-12-20, test runs only): a new one, or one
    the story set, overwritten, from the next click on - the scene shown stays
    as it is, as with gear. It goes into the run's saved state, which the
    engine puts in place before the next click or jump. Counts as a step, so a
    click based on the state before it gets the run as it is."""
    await _may_test(tester, owner)
    parts = _variable_path(name)
    data = _variable_value(value)
    run = await _load_run(tester, owner, story_id)
    if run["status"] != "active":
        raise TestRunConflict(await _view(run))
    try:
        state = json.loads(run["state"])
    except ValueError:
        state = None
    active = state.get("active") if isinstance(state, dict) else None
    if not isinstance(active, dict):
        raise TestRunError("This run's state can't take variables: start again", 409)
    target = active
    for depth, part in enumerate(parts[:-1]):
        inner = target.get(part)
        if inner is None:
            inner = target[part] = {}
        elif not isinstance(inner, dict):
            raise TestRunError(f"${'.'.join(parts[:depth + 1])} isn't an object with parts", 422)
        target = inner
    target[parts[-1]] = data
    saved = json.dumps(state, separators=(",", ":"), ensure_ascii=False)
    if len(saved) > _STATE_MAX:
        raise TestRunError("The run's saved state would grow over 64 KB", 422)
    written = "$" + ".".join(parts)
    shown = json.dumps(data, ensure_ascii=False) if isinstance(data, str) else json.dumps(data)
    listed = [entry for entry in run.get("variablesSet") or [] if entry["name"] != written]
    listed = (listed + [{"name": written, "value": shown}])[-_VARIABLES_SET_MAX:]
    return await _view(await _save_run(
        run, {"state": saved, "variablesSet": listed, **_variable_changes(run, saved, mine=parts[0])}
    ))


# ── End ────────────────────────────────────────────────────────────────────

@transactional
async def _store_end(run: dict) -> bool:
    # Only the run just read: a Start again in another tab meanwhile stays.
    result = await get_database().test_runs.delete_one({"_id": run["_id"], "token": run["token"], "seq": run["seq"]})
    if not result.deleted_count:
        return False
    await _release_copy(run["snapshotId"], run["_id"])
    return True


async def end(tester: str, owner: str, story_id: str) -> dict:
    """End (2026-12-20): the tester is done with a run that has ended, and it
    is deleted with all it kept - its copy of the party, the engine's frame and
    cookie, the summary, and the copy of the story it played unless another run
    plays that too - so the next Play on server starts a new one. Only an
    ended run: one still going ends with Flee or Break first. Break's entry in
    the test log stays, for the author. The engine's worker for the run can't
    be reached without the run's token, and ends itself after 2 minutes idle."""
    await _may_test(tester, owner)
    run = await _load_run(tester, owner, story_id)
    if run["status"] != "ended":
        raise TestRunError("The test run is still going: Flee or Break ends it first", 409)
    if not await _store_end(run):
        raise TestRunConflict(await _view(await _load_run(tester, owner, story_id)))
    return {"ok": True}


# ── The clean-up (scripts/cleanup_test_runs.py) ────────────────────────────
#
# End deletes a run with its copy of the story, but a tester may close the tab
# instead. The clean-up deletes the runs nobody touched for TEST_RUN_DAYS,
# ended or not, and the copies no run plays. Live stories' copies (without the
# `test:` prefix) and the test log of Break the thread are never touched.

@transactional
async def _delete_untouched(run_id: str) -> bool:
    runs = get_database().test_runs
    run = await runs.find_one({"_id": run_id})
    if run is None or not _untouched(run):
        return False
    await runs.delete_one({"_id": run_id})
    await _release_copy(run["snapshotId"], run_id)
    return True


@transactional
async def _delete_unplayed(snapshot_id: str) -> bool:
    db = get_database()
    # Read first: a start that takes this copy meanwhile writes to it, and conflicts.
    await db.story_snapshots.find_one({"_id": snapshot_id}, {"runs": 1})
    if await db.test_runs.find_one({"snapshotId": snapshot_id}, {"_id": 1}):
        return False
    await db.story_snapshots.delete_one({"_id": snapshot_id})
    return True


async def cleanup_test_runs(apply: bool, owner: Optional[str] = None) -> dict:
    """The clean-up's plan, and with apply=True its deletions: {"runs": [...],
    "copies": [...]}, each entry with its `action`: "keep", "delete" (dry run),
    "deleted", or "changed" (touched since the list was made, so it stays).
    `owner` limits it to one author's stories (the tests, on a shared database)."""
    db = get_database()
    runs = [run async for run in db.test_runs.find(
        {"owner": owner} if owner else {},
        {"tester": 1, "owner": 1, "storyId": 1, "snapshotId": 1, "status": 1, "updatedAt": 1},
    )]
    # Only ids that begin with "test:" (";" comes right after ":").
    test_copies = {"_id": {"$gte": "test:", "$lt": "test;"}, **({"storyAuthor": owner} if owner else {})}
    copies = [copy async for copy in db.story_snapshots.find(test_copies, {"name": 1, "createdAt": 1})]
    for run in runs:
        run["action"] = "delete" if _untouched(run) else "keep"
        if apply and run["action"] == "delete":
            run["action"] = "deleted" if await _delete_untouched(run["_id"]) else "changed"
    played = {run["snapshotId"] for run in runs if run["action"] in ("keep", "changed")}
    for copy in copies:
        copy["action"] = "keep" if copy["_id"] in played else "delete"
        if apply and copy["action"] == "delete":
            copy["action"] = "deleted" if await _delete_unplayed(copy["_id"]) else "changed"
    return {"runs": runs, "copies": copies}


# ── Break the thread ───────────────────────────────────────────────────────

@transactional
async def _store_break(run: dict, entry: dict) -> bool:
    db = get_database()
    result = await db.test_runs.update_one(
        {"_id": run["_id"], "seq": run["seq"], "token": run["token"], "status": "active"},
        {"$set": {"status": "ended", "ending": {"kind": "broke", "value": None}, "breakId": entry["_id"],
                  "updatedAt": _utc_now().isoformat()}},
    )
    if not result.modified_count:
        return False
    await db.test_break_log.insert_one(entry)
    return True


async def break_thread(tester: str, owner: str, story_id: str, seq: int) -> dict:
    """Break the thread: the test run ends at the click, with what it did so
    far. The questions come after and may be skipped (break_answers)."""
    await _may_test(tester, owner)
    run = await _active(tester, owner, story_id, seq)
    entry = {
        "_id": secrets.token_urlsafe(12),
        "owner": owner,
        "storyId": story_id,
        "snapshotId": run["snapshotId"],
        "tester": tester,
        "scene": run["scene"]["name"],
        "answer": None,
        "note": None,
        "at": _utc_now().isoformat(),
    }
    if not await _store_break(run, entry):
        raise TestRunConflict(await _view(await _load_run(tester, owner, story_id)))
    return await _view(await _load_run(tester, owner, story_id))


async def break_answers(tester: str, owner: str, story_id: str, answer: str, note: Optional[str]) -> dict:
    """What frayed the thread, for the test log (plain text, shown to no player)."""
    await _may_test(tester, owner)
    if answer not in BREAK_ANSWERS:
        raise TestRunError("Not one of the answers", 422)
    note = (note or "").strip() or None
    if note and len(note) > BREAK_NOTE_MAX:
        raise TestRunError(f"The note holds at most {BREAK_NOTE_MAX} characters", 422)
    run = await _load_run(tester, owner, story_id)
    if not run.get("breakId"):
        raise TestRunError("This test run's thread wasn't broken", 409)
    db = get_database()
    result = await db.test_break_log.update_one(
        {"_id": run["breakId"], "tester": tester, "answer": None}, {"$set": {"answer": answer, "note": note}}
    )
    if not result.modified_count:
        raise TestRunError("The answers were given already", 409)
    return {"ok": True}
