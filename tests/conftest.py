import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "python"), str(ROOT / "example"), str(ROOT / "tests")]


def node(script: str, given):
    """What a script in this folder answers. Both ways as JSON."""
    done = subprocess.run(["node", str(ROOT / "tests" / script)], input=json.dumps(given).encode(), capture_output=True, timeout=600)
    assert done.returncode == 0, done.stderr.decode()
    return json.loads(done.stdout)


def told(spend) -> dict:
    """A spend, as a node tells it to the reader in JavaScript."""
    return {"parent_coin_info": spend.coin.parent_coin_info.hex(), "amount": int(spend.coin.amount), "puzzle_reveal": bytes(spend.puzzle_reveal).hex()}
