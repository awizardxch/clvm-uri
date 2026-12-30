"""Links to files that a program on the Chia blockchain makes. Any collection can use them.

    clvm://<coin id>/<name>        such as clvm://20cd...64ae2/7-1234567-89.svg

The coin id is in lowercase hex. The name is everything after it, and has only letters, digits and . _ ~ - in it, so that no program
that handles links changes it on the way.

The coin is an index: it was spent, and among the conditions of its puzzle is the remark (1 "clvm-uri" "index" PROGRAM FILE ...).
PROGRAM and each FILE is a list of coin ids, in order. Each of those was spent, with the remark (1 "clvm-uri" "page" BYTES), and their
bytes one after another are the file. PROGRAM is one serialized CLVM program in its shortest form, without back-references and with nothing
after it. It runs with the solution (name file ...), and the atom that it returns is what the link stands for.

The puzzle of an index or a page must be nothing but its quoted conditions, (q . conditions), and is read without running it. A coin id is
a hash of the puzzle, so nobody can give a reader anything else than what was published, whoever is asked for the coins. A solution
would be only somebody's word.

A link comes from strangers, so a reader keeps to the limits below. Whoever uses it compares the SHA-256 of what comes out with the one in
the NFT, as for any other link. A program may use only the operators in OPS, at the costs given there, and any other is an error. So a
link is read in the same way everywhere, and still is when Chia gets new operators or changes what they cost.

A spend cannot be changed or taken back, so what a link stands for never changes, and needs no site and no storage that anyone pays for.
"""
from __future__ import annotations

import hashlib
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import CoinSpend, make_spend
from chia_rs import Coin
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

REMARK, TAG = 1, b"clvm-uri"
PAGE = 210_000                                    # bytes in one spend: about a quarter of a block
MOST_PAGES = 100                                  # of all the files together
MOST_BYTES = 16 << 20                             # of all the files together
MOST_FILES = 16                                   # besides the program
MOST_COST = 100_000_000                           # for a run. A block may cost a hundred times as much
LONGEST = 1024                                    # bytes of a number to multiply or divide
LINK = re.compile(r"clvm://([0-9a-f]{64})/([A-Za-z0-9._~-]*)")

SpendOf = Callable[[bytes32], Awaitable[CoinSpend]]


class Unreadable(ValueError):
    """There is nothing here that this link could stand for."""


def _remark(parent: bytes32, kind: str, *what) -> CoinSpend:
    """A coin that holds nothing. Its puzzle is the remark itself, so nobody can spend it with another, and it needs no signature."""
    puzzle = Program.to((1, [[REMARK, TAG, kind, *what]]))
    return make_spend(Coin(parent, puzzle.get_tree_hash(), uint64(0)), puzzle, Program.to([]))


def publish(parent: bytes32, program: bytes, *files: bytes) -> list[CoinSpend]:
    """The spends that put a program and its files on chain, the index last. `parent` must create each of these coins."""
    pages = [[_remark(parent, "page", file[i:i + PAGE]) for i in range(0, len(file), PAGE)] for file in (program, *files)]
    index = _remark(parent, "index", *([page.coin.name() for page in file] for file in pages))
    return [*dict.fromkeys(page for file in pages for page in file), index]


def link(index: bytes32) -> str:
    """What every link to it begins with."""
    return f"clvm://{index.hex()}/"


def index_of(beginning: str) -> bytes32 | None:
    """The coin that `link` made this from."""
    found = LINK.fullmatch(beginning)
    return bytes32.fromhex(found[1]) if found and not found[2] else None


def _said(coin_id: bytes32, spend: CoinSpend, kind: bytes) -> Program:
    """What the remark says. Only what the coin id vouches for counts."""
    puzzle = Program.from_bytes(bytes(spend.puzzle_reveal))
    if Coin(spend.coin.parent_coin_info, puzzle.get_tree_hash(), spend.coin.amount).name() != coin_id:
        raise Unreadable(f"this is not coin {coin_id.hex()}")
    if puzzle.listp() and puzzle.first().atom == b"\1":
        for condition in _items(puzzle.rest()):
            said = _items(condition)
            if len(said) >= 3 and [x.atom for x in said[:3]] == [b"\1", TAG, kind]:
                return condition.at("rrr")
    raise Unreadable(f"coin {coin_id.hex()} is no {kind.decode()}")


def _items(what: Program) -> list[Program]:
    """The items of a list, and none if it is not one to its end."""
    out = []
    while what.listp():
        out.append(what.first())
        what = what.rest()
    return out if what.nullp() else []


def parse(program: bytes):
    """The program as pairs (tuples) and atoms (bytes). Only its shortest form counts, so that it is written in one way."""
    at, open_ = 0, []                             # pairs that lack their second half
    while True:
        first = program[at] if at < len(program) else 0xfe
        at += 1
        if first == 0xff:
            open_.append([])
            continue
        if first < 0x80:
            node = program[at - 1:at]
        else:
            if (more := next((i for i, end in enumerate((0xc0, 0xe0, 0xf0, 0xf8)) if first < end), None)) is None:
                raise Unreadable("this is no program")
            size = int.from_bytes(bytes([first & (0x3f >> more)]) + program[at:at + more], "big")
            node = program[at + more:at + more + size]
            at += more + size
            if size < (0, 0x40, 0x2000, 0x100000)[more] or len(node) != size or (size == 1 and node[0] < 0x80):
                raise Unreadable("the program is not written in the one way")
        while open_ and open_[-1]:
            node = (open_.pop()[0], node)
        if open_:
            open_[-1].append(node)
        elif at == len(program):
            return node
        else:
            raise Unreadable("something follows the program")


def _atom(x) -> bytes:
    if isinstance(x, tuple):
        raise Unreadable("a list where bytes belong")
    return x


def _pair(x) -> tuple:
    if not isinstance(x, tuple):
        raise Unreadable("bytes where a list belongs")
    return x


def _number(x) -> int:
    return int.from_bytes(_atom(x), "big", signed=True)


def _bytes(n: int) -> bytes:
    return n.to_bytes(((n if n >= 0 else ~n).bit_length() + 8) // 8, "big", signed=True) if n else b""


def _size(n: int) -> int:
    """How many bytes a number has, without its sign."""
    return (n.bit_length() + 7) // 8


def _small(x) -> int:
    if len(_atom(x)) > 4:
        raise Unreadable("a number that is too long")
    return _number(x)


def _short(args) -> list[int]:
    if any(len(_atom(x)) > LONGEST for x in args):       # with longer ones, the time would grow faster than the cost
        raise Unreadable("a number that is too long")
    return [_number(x) for x in args]


def _op(count, base, each, byte, work):
    """What an operator does, after it took what it costs: so much, so much for each argument, and so much for each of their bytes."""
    def run_(args, pay):
        if count is not None and len(args) != count:
            raise Unreadable("wrong number of arguments")
        pay(base + each * len(args) + (byte and byte * sum(len(_atom(x)) for x in args)))
        return work(args, pay)
    return run_


def _new(n: int, pay) -> bytes:
    out = _bytes(n)
    pay(10 * len(out))
    return out


def _sums(base, each, work):
    return _op(None, base, each, 3, lambda args, pay: _new(work([_number(x) for x in args]), pay))


def _fold(work, start):
    def run_(numbers):
        out = start
        for n in numbers:
            out = work(out, n)
        return out
    return run_


def _sha256(args, pay):
    pay(320)
    return hashlib.sha256(b"".join(args)).digest()


def _substr(args, pay):
    if len(args) not in (2, 3):
        raise Unreadable("wrong number of arguments")
    pay(1)
    whole, start = _atom(args[0]), _small(args[1])
    end = _small(args[2]) if len(args) == 3 else len(whole)
    if not 0 <= start <= end <= len(whole):
        raise Unreadable("no such part")
    part = memoryview(whole)[start:end]                  # it costs next to nothing, so it copies next to nothing
    return part if len(part) > 64 else bytes(part)


def _multiply(args, pay):
    pay(92)
    numbers = _short(args)
    out, size = (numbers[0], len(args[0])) if args else (1, 0)
    for x, n in zip(args[1:], numbers[1:]):
        pay(885 + 6 * (size + len(x)) + size * len(x) // 128)
        out *= n
        size = _size(out)
    return _new(out, pay)


def _divided(base, byte, pick):
    def work(args, pay):
        a, b = _short(args)
        if b == 0:
            raise Unreadable("division by zero")
        return pick(*divmod(a, b), pay)                  # both round down, as CLVM does
    return _op(2, base, 0, byte, work)


def _shift(base, signed):
    def work(args, pay):
        value, by = _atom(args[0]), _small(args[1])
        if abs(by) > 65535:
            raise Unreadable("shifted too far")
        pay(3 * len(value))
        n = int.from_bytes(value, "big", signed=signed)
        out = n << by if by >= 0 else n >> -by
        pay(3 * _size(out))
        return _new(out, pay)
    return _op(2, base, 0, 0, work)


def _truth(yes) -> bytes:
    return b"\1" if yes else b""


OPS = {                                           # besides q (1) and a (2). A pair is never nil
    3: _op(3, 33, 0, 0, lambda x, pay: x[2] if x[0] == b"" else x[1]),                                                 # i
    4: _op(2, 50, 0, 0, lambda x, pay: (x[0], x[1])),                                                                  # c
    5: _op(1, 30, 0, 0, lambda x, pay: _pair(x[0])[0]),                                                                # f
    6: _op(1, 30, 0, 0, lambda x, pay: _pair(x[0])[1]),                                                                # r
    7: _op(1, 19, 0, 0, lambda x, pay: _truth(isinstance(x[0], tuple))),                                               # l
    9: _op(2, 117, 0, 1, lambda x, pay: _truth(bytes(x[0]) == bytes(x[1]))),                                           # =
    10: _op(2, 117, 0, 1, lambda x, pay: _truth(bytes(x[0]) > bytes(x[1]))),                                           # >s
    11: _op(None, 87, 134, 2, _sha256),
    12: _substr,
    13: _op(1, 173, 0, 1, lambda x, pay: _new(len(x[0]), pay)),                                                        # strlen
    14: _op(None, 142, 135, 13, lambda x, pay: b"".join(x)),                                                           # concat
    16: _sums(99, 320, sum),                                                                                           # +
    17: _sums(99, 320, lambda n: n[0] - sum(n[1:]) if n else 0),                                                       # -
    18: _multiply,
    19: _divided(988, 4, lambda q, r, pay: _new(q, pay)),                                                              # /
    20: _divided(1116, 6, lambda q, r, pay: (_new(q, pay), _new(r, pay))),                                             # divmod
    21: _op(2, 498, 0, 2, lambda x, pay: _truth(_number(x[0]) > _number(x[1]))),                                       # >
    22: _shift(596, True),                                                                                             # ash
    23: _shift(277, False),                                                                                            # lsh
    24: _sums(100, 264, _fold(int.__and__, -1)),                                                                       # logand
    25: _sums(100, 264, _fold(int.__or__, 0)),                                                                         # logior
    26: _sums(100, 264, _fold(int.__xor__, 0)),                                                                        # logxor
    27: _op(1, 331, 0, 3, lambda x, pay: _new(~_number(x[0]), pay)),                                                   # lognot
    32: _op(1, 200, 0, 0, lambda x, pay: _truth(x[0] == b"")),                                                         # not
    33: _op(None, 200, 300, 0, lambda x, pay: _truth(any(a != b"" for a in x))),
    34: _op(None, 200, 300, 0, lambda x, pay: _truth(all(a != b"" for a in x))),
    61: _divided(988, 4, lambda q, r, pay: _new(r, pay)),                                                              # %
}


def _look(path: bytes, env, pay):
    """What is at this place in the solution."""
    path = bytes(path)
    bits, zeros = int.from_bytes(path, "big"), len(path) - len(path.lstrip(b"\0"))
    pay(44 + 4 * zeros + 4 * max(bits.bit_length() - 1, 0))
    if bits == 0:
        return b""
    for i in range(bits.bit_length() - 1):
        env = _pair(env)[path[-1 - i // 8] >> i % 8 & 1]
    return env


def run(node, where, most: int = MOST_COST) -> tuple[int, bytes | tuple]:
    """The cost of a program, and what it returns."""
    cost, waiting = 0, []                         # operators whose arguments are being worked out: [operator, those left, solution, those done]

    def pay(n: int) -> None:
        nonlocal cost
        cost += n
        if cost > most:
            raise Unreadable("the program costs too much")

    while True:
        value = call = None
        if not isinstance(node, tuple):
            value = _look(node, where, pay)
        elif isinstance(node[0], tuple):          # ((op) args): the arguments as they are
            (op, end), left, args = node[0], node[1], []
            if isinstance(op, tuple) or isinstance(end, tuple):
                raise Unreadable("a list where an operator belongs")
            pay(90)
            while isinstance(left, tuple):
                args.append(left[0])
                left = left[1]
            call = op, args
        elif node[0] == b"\1":
            pay(20)
            value = node[1]
        else:
            pay(1)
            waiting.append([node[0], node[1], where, []])
        while True:                               # give it to the operator that waits for it, and work that out once it has them all
            if call is None:
                if value is not None:
                    if not waiting:
                        return cost, value
                    waiting[-1][3].append(value)
                    value = None
                last = waiting[-1]
                if isinstance(last[1], tuple):
                    (node, last[1]), where = last[1], last[2]
                    break
                if last[1]:
                    raise Unreadable("arguments that are no list")
                op, _, _, args = waiting.pop()
            else:
                (op, args), call = call, None
            if op == b"\2":
                pay(90)
                if len(args) != 2:
                    raise Unreadable("wrong number of arguments")
                node, where = args
                break
            if len(op) != 1 or op[0] not in OPS:
                raise Unreadable(f"an operator that no program may have: {op.hex()}")
            value = OPS[op[0]](args, pay)


@dataclass(frozen=True)
class View:
    program: bytes
    files: tuple[bytes, ...]

    def draw(self, name: str) -> bytes:
        """The file. It counts only if its SHA-256 is the one that came with the link."""
        solution = b""
        for file in reversed(self.files):
            solution = file, solution
        _, out = run(parse(self.program), (name.encode(), solution))
        return bytes(_atom(out))


async def read(spend_of: SpendOf, index: bytes32) -> View:
    """The program and its files. They never change, so they are read once for all links that begin alike."""
    ids = [[page.atom for page in _items(file)] or [None] * file.listp() if file.listp() or file.nullp() else [None]
           for file in _items(_said(index, await spend_of(index), b"index"))]
    if not ids or any(i is None or len(i) != 32 for file in ids for i in file):
        raise Unreadable("the index does not name coins")
    if sum(map(len, ids)) > MOST_PAGES or len(ids) > 1 + MOST_FILES:
        raise Unreadable("too many pages or files")
    files, size = [], 0
    for file in ids:
        parts = []
        for i in file:
            part = _items(_said(bytes32(i), await spend_of(bytes32(i)), b"page"))[:1]
            if not part or (part := part[0].atom) is None or (size := size + len(part)) > MOST_BYTES:
                raise Unreadable("a page is no bytes, or there are too many")
            parts.append(part)
        files.append(b"".join(parts))
    return View(files[0], tuple(files[1:]))
