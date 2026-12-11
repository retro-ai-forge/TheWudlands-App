"""After a committed write, a failed re-read of the player never turns the
answer into an error (backend.routes.characters._player_after_commit).

On 2026-12-06 a character was saved and the read after it hit an expired
database login (Firestore code 391): the wizard said "Could not save" for a
hero that existed, and every retry was refused as "slot taken".
"""

import pytest
from pymongo.errors import OperationFailure

from backend.routes import characters as characters_routes
from backend.routes import models as models_routes

REAUTH = OperationFailure("Missing or invalid authentication.", code=391)


class _Player:
    def to_dict(self):
        return {"address": "addr", "characters": [{"id": "c1"}]}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def sleep(_seconds):
        return None

    monkeypatch.setattr(characters_routes.asyncio, "sleep", sleep)


def _get_player_failing(times: int):
    calls = {"n": 0}

    async def get_player(address, character_id=None):
        calls["n"] += 1
        if calls["n"] <= times:
            raise REAUTH
        return _Player()

    return get_player, calls


async def test_a_read_that_works_answers_with_the_player(monkeypatch):
    get_player, calls = _get_player_failing(0)
    monkeypatch.setattr(characters_routes, "get_player", get_player)
    assert await characters_routes._player_after_commit("addr", "c1") == {"address": "addr", "characters": [{"id": "c1"}]}
    assert calls["n"] == 1


async def test_a_failed_read_is_tried_again(monkeypatch):
    get_player, calls = _get_player_failing(2)
    monkeypatch.setattr(characters_routes, "get_player", get_player)
    assert (await characters_routes._player_after_commit("addr", "c1"))["characters"] == [{"id": "c1"}]
    assert calls["n"] == 3


async def test_a_read_that_keeps_failing_still_answers(monkeypatch):
    get_player, calls = _get_player_failing(99)
    monkeypatch.setattr(characters_routes, "get_player", get_player)
    answer = await characters_routes._player_after_commit("addr", "c1")
    assert answer == {"address": "addr", "characters": []}
    assert calls["n"] == 3
    # The bare answer fits the route's response model.
    models_routes.PlayerDataResponse(**answer)


async def test_other_errors_are_not_hidden(monkeypatch):
    async def get_player(address, character_id=None):
        raise ValueError("a bug, not the database")

    monkeypatch.setattr(characters_routes, "get_player", get_player)
    with pytest.raises(ValueError):
        await characters_routes._player_after_commit("addr", "c1")
