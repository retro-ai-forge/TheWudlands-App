"""After a committed write, a failed re-read of the player never turns the
answer into an error (backend.auth_routes._player_after_commit).

On 2026-12-06 a character was saved and the read after it hit an expired
database login (Firestore code 391): the wizard said "Could not save" for a
hero that existed, and every retry was refused as "slot taken".
"""

import pytest
from pymongo.errors import OperationFailure

from backend import auth_routes

REAUTH = OperationFailure("Missing or invalid authentication.", code=391)


class _Player:
    def to_dict(self):
        return {"address": "addr", "characters": [{"id": "c1"}]}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def sleep(_seconds):
        return None

    monkeypatch.setattr(auth_routes.asyncio, "sleep", sleep)


def _get_player_failing(times: int):
    calls = {"n": 0}

    async def get_player(address):
        calls["n"] += 1
        if calls["n"] <= times:
            raise REAUTH
        return _Player()

    return get_player, calls


async def test_a_read_that_works_answers_with_the_player(monkeypatch):
    get_player, calls = _get_player_failing(0)
    monkeypatch.setattr(auth_routes, "get_player", get_player)
    assert await auth_routes._player_after_commit("addr") == {"address": "addr", "characters": [{"id": "c1"}]}
    assert calls["n"] == 1


async def test_a_failed_read_is_tried_again(monkeypatch):
    get_player, calls = _get_player_failing(2)
    monkeypatch.setattr(auth_routes, "get_player", get_player)
    assert (await auth_routes._player_after_commit("addr"))["characters"] == [{"id": "c1"}]
    assert calls["n"] == 3


async def test_a_read_that_keeps_failing_still_answers(monkeypatch):
    get_player, calls = _get_player_failing(99)
    monkeypatch.setattr(auth_routes, "get_player", get_player)
    answer = await auth_routes._player_after_commit("addr")
    assert answer == {"address": "addr", "characters": []}
    assert calls["n"] == 3
    # The bare answer fits the route's response model.
    auth_routes.PlayerDataResponse(**answer)


async def test_other_errors_are_not_hidden(monkeypatch):
    async def get_player(address):
        raise ValueError("a bug, not the database")

    monkeypatch.setattr(auth_routes, "get_player", get_player)
    with pytest.raises(ValueError):
        await auth_routes._player_after_commit("addr")
