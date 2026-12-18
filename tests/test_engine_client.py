"""The engine client (backend/engine_client.py) against a scripted stand-in
for an engine behind Cloud Run: a refused call is tried once more, the story
goes along only when the engine asks for it, and the run's affinity cookie
comes back with its next call. No database needed."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from backend import engine_client


class _Engine:
    """Answers the next scripted (status, json, set-cookie) per call and
    records what each call sent."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("content-length") or 0)
                outer.calls.append({
                    "path": self.path,
                    "body": json.loads(self.rfile.read(length) or b"{}"),
                    "cookie": self.headers.get("cookie"),
                })
                status, answer, cookie = outer.script.pop(0)
                data = json.dumps(answer).encode() if answer is not None else b"<html>busy</html>"
                self.send_response(status)
                self.send_header("content-type", "application/json")
                if cookie:
                    self.send_header("set-cookie", f"{cookie}; Path=/; HttpOnly")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def engine(monkeypatch):
    made = []

    def make(*script):
        stub = _Engine(script)
        made.append(stub)
        monkeypatch.setenv("ENGINE_TEST_URL", stub.url)
        return stub

    monkeypatch.setattr(engine_client, "RETRY_AFTER_S", 0)
    yield make
    for stub in made:
        stub.close()


OK = {"status": "ok", "state": "s1"}
BODY = {"snapshot": {"id": "test:a:b:c"}, "run": "Rk3x9-QwZ_0a"}


async def test_a_call_cloud_run_refused_is_tried_once_more(engine):
    stub = engine((429, None, None), (200, OK, "GAESA=instance-2"))
    reply = await engine_client.call(engine_client.TEST, "step", BODY)
    assert reply.status == "ok" and reply.answer == OK
    assert reply.cookies == {"GAESA": "instance-2"}
    assert len(stub.calls) == 2


async def test_refused_twice_the_answer_is_busy(engine):
    stub = engine((429, None, None), (503, None, None))
    reply = await engine_client.call(engine_client.TEST, "step", BODY)
    assert reply.status == "busy" and reply.answer is None
    assert len(stub.calls) == 2


async def test_the_story_goes_along_only_when_the_engine_asks(engine):
    stub = engine((200, {"status": "unknown_snapshot"}, None), (200, OK, None))
    asked = []

    async def story():
        asked.append(1)
        return {"name": "Tale", "storyData": {}, "passages": [{"name": "Start"}]}

    reply = await engine_client.call(engine_client.TEST, "start", BODY, story=story)
    assert reply.status == "ok"
    assert asked == [1]
    assert "story" not in stub.calls[0]["body"]["snapshot"]
    assert stub.calls[1]["body"]["snapshot"]["story"]["passages"] == [{"name": "Start"}]


async def test_the_runs_cookie_goes_back_with_its_call_and_no_other(engine):
    stub = engine((200, OK, None), (200, OK, None))
    await engine_client.call(engine_client.TEST, "step", BODY, cookies={"GAESA": "instance-1"})
    await engine_client.call(engine_client.TEST, "step", BODY)
    assert stub.calls[0]["cookie"] == "GAESA=instance-1"
    assert stub.calls[1]["cookie"] is None


async def test_an_answer_that_isnt_the_engines_json_is_a_bad_answer(engine):
    engine((500, None, None))
    reply = await engine_client.call(engine_client.TEST, "step", BODY)
    assert reply.status == "bad_answer"


async def test_without_the_engines_address_nothing_is_called(monkeypatch):
    monkeypatch.delenv("ENGINE_TEST_URL", raising=False)
    with pytest.raises(engine_client.EngineNotSet):
        await engine_client.call(engine_client.TEST, "step", BODY)
