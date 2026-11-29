"""
balances.holds_any_asset, the key-account cleanup's safety check: offline,
with the two chain lookups replaced. A lookup that fails must never read as
"holds nothing".
"""

import pytest

from backend import balances


def _fake(assethub, hydration):
    async def fetch_tokens(base_url, address, api_key):
        if isinstance(assethub, Exception):
            raise assethub
        return assethub

    async def fetch_hydration(address):
        if isinstance(hydration, Exception):
            raise hydration
        return hydration

    return fetch_tokens, fetch_hydration


@pytest.fixture
def chains(monkeypatch):
    monkeypatch.setenv("SUBSCAN_API_KEY", "test-key")

    def use(assethub, hydration):
        fetch_tokens, fetch_hydration = _fake(assethub, hydration)
        monkeypatch.setattr(balances, "_fetch_tokens", fetch_tokens)
        monkeypatch.setattr(balances, "_fetch_hydration_tokens", fetch_hydration)

    return use


DOT = {"symbol": "DOT", "decimals": 10, "balance": "15000000000"}
EMPTY_DOT = {"symbol": "DOT", "decimals": 10, "balance": "0"}
WUD = {"symbol": "WUD", "decimals": 10, "balance": "10000000000"}
NFT = {"category": "NFTs", "asset_id": "86", "symbol": "WUD Year 1", "balance": "1"}


@pytest.mark.asyncio
async def test_an_empty_account_holds_nothing(chains):
    chains([EMPTY_DOT], [])
    assert await balances.holds_any_asset("1Empty") is False


@pytest.mark.asyncio
@pytest.mark.parametrize("assethub, hydration", [([DOT], []), ([], [WUD]), ([NFT], [])])
async def test_dot_wud_or_an_nft_on_either_chain_count(chains, assethub, hydration):
    chains(assethub, hydration)
    assert await balances.holds_any_asset("1Holder") is True


@pytest.mark.asyncio
@pytest.mark.parametrize("failing", ["assethub", "hydration"])
async def test_a_chain_that_cant_be_read_is_not_empty(chains, failing):
    error = RuntimeError("Subscan error: rate limited")
    chains(error if failing == "assethub" else [], error if failing == "hydration" else [])
    assert await balances.holds_any_asset("1Unknown") is None


@pytest.mark.asyncio
async def test_without_a_subscan_key_it_cant_tell(monkeypatch):
    monkeypatch.delenv("SUBSCAN_API_KEY", raising=False)
    assert await balances.holds_any_asset("1NoKey") is None
