"""The example collection, published on Chia's simulator and read back."""
import asyncio
import hashlib
import json
import xml.etree.ElementTree as xml

from chia._tests.util.spend_sim import sim_and_client
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.types.mempool_inclusion_status import MempoolInclusionStatus
from chia_rs import G2Element, SpendBundle

import clvm_uri
import dots
from conftest import ROOT, node, told

ANYONE = Program.to(1)                               # a coin that does what its solution says


def test_the_compiled_program_is_up_to_date():
    assert dots.compiled() == dots.PROGRAM.read_text().strip()


def test_what_it_draws():
    view = dots.view()
    for number in ("1", "42", "99999"):
        picture, metadata = view.draw(f"{number}.svg"), json.loads(view.draw(f"{number}.json"))
        assert len([e for e in xml.fromstring(picture).iter() if e.tag.endswith("circle")]) == 8
        assert metadata["format"] == "CHIP-0007" and metadata["name"] == f"Dots #{number}"
    assert view.draw("1.svg") != view.draw("2.svg")
    assert view.draw("42.svg") == (ROOT / "example" / "42.svg").read_bytes()


def test_from_publishing_to_reading():
    async def run():
        async with sim_and_client() as (sim, client):
            await sim.farm_block(ANYONE.get_tree_hash())
            [record, *_] = await client.get_coin_records_by_puzzle_hash(ANYONE.get_tree_hash(), include_spent_coins=False)
            spends = dots.spends(record.coin.name())
            fund = make_spend(record.coin, ANYONE, Program.to([[51, s.coin.puzzle_hash, s.coin.amount] for s in spends]))
            assert await client.push_tx(SpendBundle([fund, *spends], G2Element())) == (MempoolInclusionStatus.SUCCESS, None)
            await sim.farm_block()

            seen = {}

            async def spend_of(coin_id):
                found = await client.get_coin_record_by_name(coin_id)
                assert found.spent_block_index
                seen[coin_id.hex()] = spend = await client.get_puzzle_and_solution(coin_id, found.spent_block_index)
                return spend
            index = spends[-1].coin.name()
            return index, await clvm_uri.read(spend_of, index), seen
    index, view, seen = asyncio.run(run())
    names = ["42.svg", "42.json", "7.svg", ""]
    files = [dots.view().draw(name) for name in names[:3]]
    assert [view.draw(name) for name in names[:3]] == files
    cases = [{"uri": clvm_uri.link(index) + name, "sha256": hashlib.sha256(file).hexdigest()} for name, file in zip(names, [*files, b""])]
    assert node("resolve.mjs", {"coins": {i: told(s) for i, s in seen.items()}, "cases": cases}) == [*(f.hex() for f in files), None]
