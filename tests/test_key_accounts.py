"""
Key accounts (backend.key_accounts): logins with a key made in the browser.

The network-address tests are pure. The rest runs against the real database
configured via MONGODB_URI, with made-up addresses and network names that are
removed again, and races run as real parallel calls (warm_pool).
"""

import asyncio
import secrets
from datetime import datetime, timezone

import pytest
from fastapi import BackgroundTasks, HTTPException
from starlette.requests import Request
from starlette.responses import Response

from backend import key_accounts
from backend.routes.auth import (
    ChallengeRequest,
    SignedAuthMessageRequest,
    get_auth_challenge,
    verify_auth_signature,
)
from backend.db import get_database
from backend.key_accounts import NEW_PER_NETWORK_PER_DAY, network_of, note_login


# ── The visitor's network address (pure) ────────────────────────────────────

def test_the_address_added_last_by_our_proxies_counts_not_one_the_visitor_sent():
    # The visitor sent "8.8.8.8" themselves; Google's front end added the real
    # address after it, and the Next server added its own private hop.
    assert network_of("8.8.8.8, 81.2.69.160, 10.0.0.3", "127.0.0.1") == "81.2.69.160"


def test_private_and_shared_hops_are_skipped():
    assert network_of("81.2.69.160, 100.64.1.2, 169.254.1.1, 192.168.1.4", "127.0.0.1") == "81.2.69.160"


def test_an_ipv6_visitor_counts_by_the_64_block():
    assert network_of("2a02:c7f:1234:5678:aaaa:bbbb:cccc:dddd", None) == "2a02:c7f:1234:5678::/64"
    assert network_of("2a02:c7f:1234:5678::1", None) == network_of("2a02:c7f:1234:5678:ffff::9", None)


def test_skip_hops_steps_over_a_load_balancer():
    assert network_of("81.2.69.160, 34.120.0.9", None, skip_hops=1) == "81.2.69.160"


def test_no_public_address_means_no_quota():
    assert network_of(None, "127.0.0.1") is None
    assert network_of("not an address, 10.1.2.3", "::1") is None


def test_a_direct_visitor_is_read_from_the_connection():
    assert network_of(None, "81.2.69.160") == "81.2.69.160"


# ── Logins against the database ─────────────────────────────────────────────

def _address() -> str:
    return f"1TestKeyAccount{secrets.token_hex(6)}"


def _network() -> str:
    return f"test-network-{secrets.token_hex(6)}"


def _quota_id(network: str) -> str:
    return f"{key_accounts._network_hash(network)}:{datetime.now(timezone.utc):%Y-%m-%d}"


@pytest.fixture
async def cleanup(mongodb_uri):
    addresses: list[str] = []
    networks: list[str] = []
    yield addresses, networks
    db = get_database()
    for address in addresses:
        await db.key_accounts.delete_one({"_id": address})
        await db.player_characters.delete_one({"address": address})
        await db.sessions.delete_many({"address": address})
        await db.active_players.delete_one({"address": address})
    for network in networks:
        await db.key_account_quota.delete_one({"_id": _quota_id(network)})


@pytest.mark.asyncio
async def test_a_new_key_is_recorded_and_then_returns(cleanup):
    addresses, networks = cleanup
    address, network = _address(), _network()
    addresses.append(address)
    networks.append(network)

    assert await note_login(address, key=True, network=network) == "new"
    assert await note_login(address, key=True, network=network) == "returning"

    doc = await get_database().key_accounts.find_one({"_id": address})
    assert doc["walletLoginAt"] is None
    assert doc["lastVisitAt"] >= doc["createdAt"]
    info = await key_accounts.key_account_info(address)
    assert info["hasWallet"] is False
    assert info["deleteAfterDaysAway"] == key_accounts.DELETE_AFTER_DAYS_AWAY
    quota = await get_database().key_account_quota.find_one({"_id": _quota_id(network)})
    assert quota["count"] == 1  # the returning visit took no second place


@pytest.mark.asyncio
async def test_a_wallet_login_makes_it_a_wallet_account_for_good(cleanup):
    addresses, _ = cleanup
    address = _address()
    addresses.append(address)
    await note_login(address, key=True, network=None)

    assert await note_login(address, key=False, network=None) == "upgraded"
    assert await note_login(address, key=False, network=None) == "wallet"
    assert (await key_accounts.key_account_info(address))["hasWallet"] is True


@pytest.mark.asyncio
async def test_a_wallet_account_is_left_alone(cleanup):
    addresses, _ = cleanup
    address = _address()
    addresses.append(address)
    assert await note_login(address, key=False, network=None) == "wallet"
    assert await key_accounts.key_account_info(address) is None


@pytest.mark.asyncio
async def test_an_account_that_already_plays_never_becomes_a_key_account(cleanup):
    addresses, networks = cleanup
    address, network = _address(), _network()
    addresses.append(address)
    networks.append(network)
    await get_database().player_characters.insert_one({"address": address, "characters": []})

    assert await note_login(address, key=True, network=network) == "wallet"
    assert await key_accounts.key_account_info(address) is None
    assert await get_database().key_account_quota.find_one({"_id": _quota_id(network)}) is None


@pytest.mark.asyncio
async def test_a_full_day_refuses_new_keys_from_that_network_only(cleanup):
    addresses, networks = cleanup
    full, other = _network(), _network()
    networks += [full, other]
    await get_database().key_account_quota.insert_one(
        {"_id": _quota_id(full), "count": NEW_PER_NETWORK_PER_DAY, "expiresAt": datetime.now(timezone.utc)}
    )
    refused, allowed = _address(), _address()
    addresses += [refused, allowed]

    assert await note_login(refused, key=True, network=full) == "refused"
    assert await key_accounts.key_account_info(refused) is None
    assert await note_login(allowed, key=True, network=other) == "new"


@pytest.mark.asyncio
async def test_a_returning_key_passes_a_full_day(cleanup):
    addresses, networks = cleanup
    address, network = _address(), _network()
    addresses.append(address)
    networks.append(network)
    await note_login(address, key=True, network=network)
    await get_database().key_account_quota.update_one(
        {"_id": _quota_id(network)}, {"$set": {"count": NEW_PER_NETWORK_PER_DAY}}
    )
    assert await note_login(address, key=True, network=network) == "returning"


@pytest.mark.asyncio
async def test_concurrent_first_logins_of_one_key_record_it_once(cleanup, warm_pool):
    addresses, networks = cleanup
    address, network = _address(), _network()
    addresses.append(address)
    networks.append(network)

    outcomes = await asyncio.gather(*(note_login(address, key=True, network=network) for _ in range(6)))

    assert sorted(outcomes).count("new") == 1, outcomes
    assert set(outcomes) <= {"new", "returning"}
    assert await get_database().key_accounts.count_documents({"_id": address}) == 1
    quota = await get_database().key_account_quota.find_one({"_id": _quota_id(network)})
    assert quota["count"] == 1


@pytest.mark.asyncio
async def test_concurrent_new_keys_never_pass_the_daily_cap(cleanup, warm_pool):
    addresses, networks = cleanup
    network = _network()
    networks.append(network)
    await get_database().key_account_quota.insert_one(
        {"_id": _quota_id(network), "count": NEW_PER_NETWORK_PER_DAY - 1, "expiresAt": datetime.now(timezone.utc)}
    )
    racers = [_address() for _ in range(4)]
    addresses += racers

    outcomes = await asyncio.gather(*(note_login(a, key=True, network=network) for a in racers))

    assert sorted(outcomes) == ["new", "refused", "refused", "refused"], outcomes
    quota = await get_database().key_account_quota.find_one({"_id": _quota_id(network)})
    assert quota["count"] == NEW_PER_NETWORK_PER_DAY


# ── The login route with a key ──────────────────────────────────────────────

def _request(forwarded_for: str) -> Request:
    return Request({
        "type": "http",
        "headers": [(b"x-forwarded-for", forwarded_for.encode())],
        "client": ("127.0.0.1", 50000),
    })


async def _signed_login(forwarded_for: str, key: bool):
    from substrateinterface import Keypair, KeypairType

    pair = Keypair.create_from_mnemonic(Keypair.generate_mnemonic(), crypto_type=KeypairType.SR25519, ss58_format=0)
    challenge = await get_auth_challenge(ChallengeRequest(address=pair.ss58_address))
    payload = SignedAuthMessageRequest(
        address=pair.ss58_address,
        message=challenge.message,
        signature="0x" + pair.sign(challenge.message).hex(),
        nonce=challenge.nonce,
        keyAccount=key,
    )
    return pair.ss58_address, verify_auth_signature(payload, _request(forwarded_for), Response(), BackgroundTasks())


@pytest.mark.asyncio
async def test_the_login_route_records_a_key_account(cleanup):
    addresses, networks = cleanup
    network = "81.2.69.161"
    networks.append(network)
    address, login = await _signed_login(f"{network}, 10.0.0.3", key=True)
    addresses.append(address)

    answer = await login

    assert answer["address"] == address
    assert (await key_accounts.key_account_info(address))["hasWallet"] is False


@pytest.mark.asyncio
async def test_the_login_route_refuses_a_new_key_on_a_full_day(cleanup):
    addresses, networks = cleanup
    network = "81.2.69.162"
    networks.append(network)
    await get_database().key_account_quota.update_one(
        {"_id": _quota_id(network)},
        {"$set": {"count": NEW_PER_NETWORK_PER_DAY, "expiresAt": datetime.now(timezone.utc)}},
        upsert=True,
    )
    address, login = await _signed_login(network, key=True)
    addresses.append(address)

    with pytest.raises(HTTPException) as refused:
        await login
    assert refused.value.status_code == 429
    assert refused.value.detail == key_accounts.QUOTA_REFUSED
    assert await get_database().sessions.find_one({"address": address}) is None


# ── What needs a wallet (decision 4): the market and submitting ──────────────

@pytest.mark.asyncio
async def test_a_key_account_without_a_wallet_cannot_trade_or_submit(cleanup):
    from backend.routes.market import MarketOfferRequest, accept_market_offer, create_market_offer
    from backend.routes.reviews import submit_twine_story_for_review

    addresses, _ = cleanup
    address = _address()
    addresses.append(address)
    await note_login(address, key=True, network=None)
    offer = MarketOfferRequest.model_validate({"instanceIds": [], "balances": {}, "ask": {"itemId": "wood_1", "qty": 1}})

    for call in (
        create_market_offer("c1", offer, address),
        accept_market_offer("c1", "o1", address),
        submit_twine_story_for_review("s1", address),
    ):
        with pytest.raises(HTTPException) as refused:
            await call
        assert refused.value.status_code == 403
        assert "needs a wallet" in refused.value.detail


@pytest.mark.asyncio
async def test_once_a_wallet_signed_in_the_gate_opens(cleanup):
    from backend.routes.reviews import submit_twine_story_for_review

    addresses, _ = cleanup
    address = _address()
    addresses.append(address)
    await note_login(address, key=True, network=None)
    await note_login(address, key=False, network=None)  # the key now lives in a wallet

    # Past the gate: the next refusal is the ordinary "no such story".
    with pytest.raises(HTTPException) as refused:
        await submit_twine_story_for_review("no-such-story", address)
    assert refused.value.status_code == 404
