"""
Calls to the story engines, the control layer's side of the engine's API
(twinejs-integrated/APP_INTEGRATION_HEADLESS.md "The engine's API").

- Which engine: `ENGINE_TEST_URL` and `ENGINE_LIVE_URL`, the services'
  addresses (locally a local engine, such as http://127.0.0.1:8080). The
  caller picks the engine by where the story came from (twine_review plays
  on engine-test, twine_live on engine-live), never by anything a browser
  sends (ARCHITECTURE.md "Every click").
- Who may call: Cloud Run lets a call through only with a Google ID token of
  an account that holds run.invoker on the engine, which the main service's
  account does (scripts/deploy_engines.sh). On Cloud Run the token comes from
  the metadata server and is kept until shortly before it runs out. A local
  engine (http://) gets none.
- The same instance: Cloud Run's session affinity cookie. The caller keeps it
  per run and sends it back with each call of that run, so the run's next
  click reaches the instance that keeps its worker (any instance can play it,
  only slower).
- A refused call: when every instance is busy Cloud Run holds a call up to
  10 s, then answers 429. Such a call, and one that didn't get through (503
  and the like, no connection), is tried once more after a few seconds; then
  the answer is `busy` (ARCHITECTURE.md "While a click is on its way").
- A story the engine has no page for (`unknown_snapshot`): the same call
  again, with the story.

Engine calls are safe to repeat: the engine keeps nothing that decides an
answer, every call brings its state, and its random numbers are seeded per
run. `requests` blocks, so calls run in a thread pool of their own: a slow
engine never holds up the backend's other outgoing calls.
"""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from http.cookiejar import DefaultCookiePolicy
from typing import Awaitable, Callable, Dict, Optional

import requests

TEST = "test"
LIVE = "live"
_URL_SETTINGS = {TEST: "ENGINE_TEST_URL", LIVE: "ENGINE_LIVE_URL"}

# One try: Cloud Run's queue (up to 10 s) and the engine's own limit (10 s in
# all), with room for the network.
CALL_TIMEOUT_S = 25
RETRY_AFTER_S = 3
# Answers Cloud Run gives when a call didn't reach a working instance.
_TRY_AGAIN = {429, 502, 503, 504}
# Google's ID tokens last an hour.
_TOKEN_KEPT_S = 45 * 60

_POOL = ThreadPoolExecutor(max_workers=32, thread_name_prefix="engine")
_local = threading.local()
_tokens: Dict[str, tuple] = {}
_tokens_lock = threading.Lock()


class EngineNotSet(Exception):
    """The engine's address isn't configured."""


@dataclass
class EngineAnswer:
    """`status` is the engine's own (ok, refused, story_error, time_limit,
    too_large, version_mismatch, check) or one of the client's: `busy`
    (refused twice, or no answer twice), `no_answer` (the call took longer
    than CALL_TIMEOUT_S), `bad_answer` (not the engine's JSON).
    `cookies`: the run's affinity cookies after the call, to keep."""

    status: str
    answer: Optional[dict] = None
    cookies: Dict[str, str] = field(default_factory=dict)


def engine_url(engine: str) -> str:
    setting = _URL_SETTINGS[engine]
    url = os.getenv(setting, "").strip().rstrip("/")
    if not url:
        raise EngineNotSet(f"{setting} is not set")
    return url


def _session() -> requests.Session:
    """One connection pool per thread, keeping no cookies of its own: each
    run's cookies go with its calls only, never into another run's."""
    session = getattr(_local, "session", None)
    if session is None:
        session = requests.Session()
        session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
        _local.session = session
    return session


def _id_token(url: str) -> Optional[str]:
    if not url.startswith("https://"):
        return None
    with _tokens_lock:
        kept = _tokens.get(url)
        if kept and time.monotonic() - kept[1] < _TOKEN_KEPT_S:
            return kept[0]
    import google.auth.transport.requests
    import google.oauth2.id_token

    token = google.oauth2.id_token.fetch_id_token(google.auth.transport.requests.Request(), url)
    with _tokens_lock:
        _tokens[url] = (token, time.monotonic())
    return token


def _set_cookies(response: requests.Response) -> Dict[str, str]:
    found = {}
    for line in response.raw.headers.getlist("Set-Cookie") if response.raw is not None else []:
        pair = line.split(";", 1)[0]
        name, sep, value = pair.partition("=")
        if sep and name.strip():
            found[name.strip()] = value.strip()
    return found


def _post(url: str, call: str, body: dict, cookies: Dict[str, str]) -> tuple:
    """(HTTP status or 0 for none, the JSON answer or None, cookies set)."""
    headers = {"content-type": "application/json"}
    try:
        token = _id_token(url)
    except Exception:  # noqa: BLE001 - no token means no call; tried again like a refusal
        return 0, None, {}
    if token:
        headers["authorization"] = f"Bearer {token}"
    if cookies:
        headers["cookie"] = "; ".join(f"{name}={value}" for name, value in cookies.items())
    try:
        response = _session().post(
            f"{url}/{call}", data=json.dumps(body), headers=headers, timeout=CALL_TIMEOUT_S
        )
    except requests.Timeout:
        return -1, None, {}
    except requests.RequestException:
        return 0, None, {}
    try:
        answer = response.json()
    except ValueError:
        answer = None
    return response.status_code, answer, _set_cookies(response)


async def call(
    engine: str,
    name: str,
    body: dict,
    *,
    cookies: Optional[Dict[str, str]] = None,
    story: Optional[Callable[[], Awaitable[dict]]] = None,
) -> EngineAnswer:
    """POST /start, /step or /move. `story` gives the pinned story
    ({name, storyData, passages}) when the engine asks for it."""
    url = engine_url(engine)
    loop = asyncio.get_running_loop()
    kept = dict(cookies or {})
    tries = 0
    story_sent = False
    while True:
        status, answer, new_cookies = await loop.run_in_executor(_POOL, _post, url, name, body, kept)
        kept.update(new_cookies)
        if status == -1:
            return EngineAnswer("no_answer", None, kept)
        if status == 0 or status in _TRY_AGAIN:
            tries += 1
            if tries >= 2:
                return EngineAnswer("busy", None, kept)
            await asyncio.sleep(RETRY_AFTER_S)
            continue
        if not isinstance(answer, dict) or not isinstance(answer.get("status"), str):
            return EngineAnswer("bad_answer", None, kept)
        if answer["status"] == "unknown_snapshot" and story is not None and not story_sent:
            body = {**body, "snapshot": {**body["snapshot"], "story": await story()}}
            story_sent = True
            continue
        return EngineAnswer(answer["status"], answer, kept)
