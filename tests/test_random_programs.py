"""Random programs in three runners: Chia's own (chia_rs), and the ones in both readers. The result and the cost must be the same.

    CLVM_URI_SEED=7 CLVM_URI_PROGRAMS=200000 pytest tests/test_random_programs.py        others, or more of them
"""
import os
import random

from chia.types.blockchain_format.program import Program
from chia_rs import NO_UNKNOWN_OPS, run_chia_program

import clvm_uri
from conftest import node

SEED, HOW_MANY, MOST = int(os.environ.get("CLVM_URI_SEED", 1)), int(os.environ.get("CLVM_URI_PROGRAMS", 20_000)), 3_000_000
OPS = [2, *clvm_uri.OPS]
VALUES = [b"", b"\0", b"\1", b"\2", b"\3", b"\x7f", b"\x80", b"\xff", b"\xfe", b"\0\x80", b"\xff\x7f", b"\0\1", b"\0\0", b"\1\0", b"\xff\0\1", b"\x7f\xff\xff\xff",
          b"\x80\0\0\0", b"\0\x80\0\0\0", b"\0\0\0\0\1", b"abcdef", bytes(range(1, 34)), b"\x80" + bytes(40), b"\x7f" + b"\xff" * 64, b"\5" * 300,
          (b"\1", b""), ((b"a", b"b"), b"c")]
COUNTS = {3: 3, 4: 2, 2: 2, 5: 1, 6: 1, 7: 1, 9: 2, 10: 2, 12: 3, 13: 1, 19: 2, 20: 2, 21: 2, 22: 2, 23: 2, 27: 1, 32: 1, 61: 2}


def items(them, end=b""):
    for x in reversed(them):
        end = x, end
    return end


def make(r: random.Random, depth: int):
    x = r.random()
    if depth == 0 or x < .3:
        return r.choice([bytes([r.randrange(1, 64)]), b"\2", b"\5", b"\x0b", b"\0\5", b"\0\x80", b"", b"\1\0"])           # a path
    if x < .5:
        return b"\1", r.choice(VALUES)
    if x < .53:
        return (bytes([r.choice(OPS)]), b""), items([make(r, depth - 1) for _ in range(r.randrange(4))])
    if x < .54:
        return r.choice([b"\0\1", b"\0\x10", b"", b"\x10\0", b"\x3f"]), make(r, depth - 1)                                # no operator
    op = r.choice(OPS)
    count = COUNTS.get(op, r.randrange(5)) if r.random() < .97 else r.randrange(5)
    return bytes([op]), items([make(r, depth - 1) for _ in range(count)], b"" if r.random() < .99 else b"q")


def test_they_agree():
    r = random.Random(SEED)
    solution = Program.to((b"name", (b"file one", ((b"a", b"b"), (b"\x81", b"")))))
    programs = [bytes(Program.to(make(r, r.randrange(1, 6)))) for _ in range(HOW_MANY)]
    in_javascript = node("run.mjs", {"programs": [p.hex() for p in programs], "solution": bytes(solution).hex(), "most": MOST})
    environment, worked = clvm_uri.parse(bytes(solution)), 0
    for program, javascript in zip(programs, in_javascript, strict=True):
        try:
            cost, value = run_chia_program(program, bytes(solution), MOST, NO_UNKNOWN_OPS)
            chia = [cost, bytes(Program.to(value)).hex()]
        except Exception:
            chia = None
        try:
            cost, value = clvm_uri.run(clvm_uri.parse(program), environment, MOST)
            python = [cost, bytes(Program.to(value)).hex()]
        except clvm_uri.Unreadable:
            python = None
        assert python == chia == javascript, program.hex()
        worked += chia is not None
    assert HOW_MANY / 5 < worked < HOW_MANY
