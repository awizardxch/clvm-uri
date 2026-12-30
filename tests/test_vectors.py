"""Both readers against test-vectors.json."""
import asyncio
import hashlib
import json

import pytest
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia_rs import Coin
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

import clvm_uri
from conftest import ROOT, node

GIVEN = json.loads((ROOT / "test-vectors" / "test-vectors.json").read_text(encoding="utf8"))
CASES = GIVEN["cases"]


async def spend_of(coin_id):
    if (c := GIVEN["coins"].get(coin_id.hex())) is None:
        raise clvm_uri.Unreadable("no such coin")
    coin = Coin(bytes32.fromhex(c["parent_coin_info"]), bytes32.fromhex(c["puzzle_hash"]), uint64(c["amount"]))
    return make_spend(coin, Program.fromhex(c["puzzle_reveal"]), Program.fromhex(c["solution"]))


def file(uri, sha256):
    if not (found := clvm_uri.LINK.fullmatch(uri)):
        return None
    try:
        made = asyncio.run(clvm_uri.read(spend_of, bytes32.fromhex(found[1]))).draw(found[2])
    except clvm_uri.Unreadable:
        return None
    return made.hex() if hashlib.sha256(made).hexdigest() == sha256 else None


@pytest.mark.parametrize("case", CASES, ids=[c["case"] for c in CASES])
def test_python(case):
    assert file(case["uri"], case["sha256"]) == case["file"]


def test_javascript():
    made = node("resolve.mjs", {"coins": GIVEN["coins"], "cases": CASES})
    assert len(made) == len(CASES) and not [c["case"] for c, got in zip(CASES, made) if got != c["file"]]
