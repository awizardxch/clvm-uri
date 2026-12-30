"""Makes test-vectors.json: python test-vectors/make.py"""
import hashlib
import json
import pathlib
import sys

from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import CoinSpend, make_spend
from chia_rs import Coin
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "python"))
import clvm_uri

NOWHERE = bytes32(bytes(32))
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c63f8cfc0f01f0005000"
                    "1ffa2d2a9e50000000049454e44ae426082")
coins, cases = {}, []


def put(spend: CoinSpend) -> bytes32:
    coins[spend.coin.name().hex()] = {
        "parent_coin_info": spend.coin.parent_coin_info.hex(), "puzzle_hash": spend.coin.puzzle_hash.hex(), "amount": int(spend.coin.amount),
        "puzzle_reveal": bytes(spend.puzzle_reveal).hex(), "solution": bytes(spend.solution).hex()}
    return spend.coin.name()


def coin(puzzle, solution=(), amount=0) -> bytes32:
    puzzle = Program.to(puzzle)
    return put(make_spend(Coin(NOWHERE, puzzle.get_tree_hash(), uint64(amount)), puzzle, Program.to(list(solution))))


def quoted(*conditions):
    return (1, list(conditions))


def page(data) -> bytes32:
    return coin(quoted([1, b"clvm-uri", b"page", data]))


def index(*files) -> bytes32:
    return coin(quoted([1, b"clvm-uri", b"index", *files]))


def program(source) -> bytes32:
    return page(bytes(Program.to(source)))


def case(what, link, file, right=None):
    """`file` is what the link stands for, or None. `right` is the file whose hash the NFT has, if that is another one."""
    if isinstance(link, bytes):
        link = clvm_uri.link(link)
    want = right if right is not None else file
    cases.append({"case": what, "uri": link, "sha256": hashlib.sha256(want or b"").hexdigest(), "file": None if file is None else file.hex()})


FIRST, NAME = 5, 2                                 # paths into (name file ...)
svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><circle cx="4" cy="4" r="', b'"/></svg>'
fixed = program(FIRST)
good = index([fixed], [page(PNG)])

# ---- links that work
case("a picture that is published as it is", clvm_uri.link(good) + "picture.png", PNG)
case("the name may be empty", clvm_uri.link(good), PNG)
case("a file in several pages, one of them twice", index([fixed], [page(b"ab"), page(b"cd"), page(b"ab")]), b"abcdab")
head, tail = program([14, FIRST, [14, NAME, 11]]), [page(svg[0])]
drawn = index([head], tail, [page(svg[1])])
case("a program that makes a picture from the name", clvm_uri.link(drawn) + "3", svg[0] + b"3" + svg[1])
case("the same program, another name", clvm_uri.link(drawn) + "2.5", svg[0] + b"2.5" + svg[1])
case("every character that a name may have", clvm_uri.link(index([program(NAME)])) + "azAZ09._~-", b"azAZ09._~-")
split = bytes(Program.to([14, FIRST, (1, b"!")]))
case("a program in two pages", index([page(split[:3]), page(split[3:])], [page(b"hello")]), b"hello!")
case("other conditions beside the remark", coin(quoted([60, b"hi"], [1, b"clvm-uri", b"other", b"x"], [1, b"clvm-uri", b"index", [fixed], [page(b"x")]])), b"x")
case("the first of two index remarks counts", coin(quoted([1, b"clvm-uri", b"index", [fixed], [page(b"one")]], [1, b"clvm-uri", b"index", [fixed], [page(b"two")]])), b"one")
case("what follows the bytes of a page is ignored", index([fixed], [coin(quoted([1, b"clvm-uri", b"page", b"x", b"later"]))]), b"x")
case("the coin may have any amount", index([fixed], [coin(quoted([1, b"clvm-uri", b"page", b"x"]), amount=128)]), b"x")
case("sixteen files", index([fixed], *[[page(b"x")]] * 16), b"x")
case("a hundred pages", index([fixed], [page(b"x")] * 99), b"x" * 99)
case("an empty file", index([program(NAME)], []), b"")
count = Program.to([2, (1, [2, NAME, [4, NAME, [4, FIRST, 3]]]), [4, (1, [2, [3, FIRST, (1, [2, NAME, [4, NAME, [4, [17, FIRST, (1, 1)], 3]]]), (1, (1, b"done"))], 1]), [4, (1, 9), 0]]])
case("a program that calls itself", index([page(bytes(count))]), b"done")
numbers = [14, [19, (1, -7), (1, 2)], [61, (1, -7), (1, 2)], [22, (1, 1), (1, 9)], [23, (1, -1), (1, -4)], [27, (1, 5)],
                                                          [12, (1, b"abcdef"), (1, 2), (1, 4)], [11, (1, b"a"), (1, b"b")], [24, (1, 12), (1, 10)], [16, (1, 127), (1, 1)]]
case("operators for numbers and bytes", index([program(numbers)]), bytes(Program.to(numbers).run([]).as_atom()))

# ---- what a program may do, and what it costs
q = lambda value: (1, value)
case("an improper index remark, then a proper one", coin((1, [(1, (b"clvm-uri", (b"index", ([fixed], ([page(b"one")], b"end"))))), [1, b"clvm-uri", b"index", [fixed], [page(b"two")]]])), b"two")
case("a page of no bytes", index([fixed], [page(b"a"), page(b""), page(b"b")]), b"ab")
case("one coin with both kinds of record", index([fixed], [coin(quoted([1, b"clvm-uri", b"index", [fixed]], [1, b"clvm-uri", b"page", b"both"]))]), b"both")
case("an operator that is not allowed, in a branch that does not run", index([program([2, [3, q(1), q(q(b"ok")), q([62, q(5)])], 1])]), b"ok")
case("a path with a leading zero", index([program(b"\0\5")], [page(b"x")]), b"x")
case("arguments as they are: ((strlen) \"abc\")", index([program(([13], [b"abc"]))]), b"\3")
case("numbers come out in their shortest form", index([program([16, q(b"\0\0"), q(b"\0\xff")])]), b"\0\xff")
case("division rounds down", index([program([14, [19, q(-7), q(2)], [61, q(-7), q(2)], [5, [20, q(7), q(-2)]], [6, [20, q(7), q(-2)]]])]), b"\xfc\1\xfc\xff")
case("a list is not nil", index([program([3, q([0]), q(b"y"), q(b"n")])]), b"y")
case("a program with 30,000 levels", index([page(b"\xff\7\xff" * 30_000 + b"\xff\1\x80" + b"\x80" * 30_000)]), b"")
case("a number of 1,024 bytes may be divided", index([program([13, [19, [12, FIRST, q(0), q(1024)], q(1)]])], [page(b"\x41" * 1025)]), b"\4\0")
case("one of 1,025 bytes may not", index([program([13, [19, [12, FIRST, q(0), q(1025)], q(1)]])], [page(b"\x41" * 1025)]), None, b"\4\1")
case("nor be multiplied", index([program([13, [18, [12, FIRST, q(0), q(1025)], q(1)]])], [page(b"\x41" * 1025)]), None, b"\4\1")
big = [page(b"B" * 209_715)]                       # the smallest number of coins that reaches the limits
case("an operator on a large number", index([program([13, [16, FIRST, q(1)]])], big * 2), (419_430).to_bytes(3, "big"))
case("as many bytes as there may be", index([program([13, FIRST])], big * 80, [page(b"z" * 11)]), (16_777_200).to_bytes(4, "big"))
case("one more", index([program([13, FIRST])], big * 80, [page(b"z" * 12)]), None, (16_777_200).to_bytes(4, "big"))
# (if (strlen PAD) (count down from N) ()), where one more byte of PAD costs 1 more
again = [2, [3, FIRST, q([2, NAME, [4, NAME, [4, [17, FIRST, q(1)], 0]]]), q(q(b"done"))], 1]
costs = lambda n, pad: [3, [13, q(b"p" * pad)], [2, q(again), [4, q(again), [4, q(n), 0]]], 0]
cost = lambda n, pad: clvm_uri.run(clvm_uri.parse(bytes(Program.to(costs(n, pad)))), (b"", b""), 2 * clvm_uri.MOST_COST)[0]
times = (clvm_uri.MOST_COST - cost(40_000, 200)) // (cost(40_001, 200) - cost(40_000, 200)) + 40_000
while cost(times, 200) > clvm_uri.MOST_COST:
    times -= 1
pad = 200 + clvm_uri.MOST_COST - cost(times, 200)
assert cost(times, pad) == clvm_uri.MOST_COST == cost(times, pad + 1) - 1
case("a program that costs exactly 100,000,000", index([program(costs(times, pad))]), b"done")
case("a program that costs 100,000,001", index([program(costs(times, pad + 1))]), None, b"done")

# ---- links that stand for nothing
case("the hash in the NFT is another one", clvm_uri.link(good), None, b"something else")
at = clvm_uri.link(good)
for what, link in {"another scheme": at.replace("clvm:", "https:"), "uppercase hex": "clvm://" + good.hex().upper() + "/", "an uppercase scheme": at.replace("clvm", "CLVM"),
                   "0x before the coin id": "clvm://0x" + good.hex() + "/", "a short coin id": "clvm://" + good.hex()[:-2] + "/", "no slash after the coin id": at[:-1],
                   "a second slash": at + "a/b", "a query": at + "a?b", "a fragment": at + "a#b", "a percent sign": at + "a%20b", "a line break at the end": at + "a\n",
                   "a letter outside ASCII": at + "\u00e9", "a plus sign": at + "a+b", "a space": at + "a b", "three slashes": at.replace("//", "///"), "a port": at[:-1] + ":80/"}.items():
    case(what, link, None, PNG)
unknown = bytes32(b"\7" * 32)
case("a coin that nobody knows", unknown, None, PNG)
case("a page that nobody knows", index([fixed], [unknown]), None, PNG)
case("a page is not an index", page(PNG), None, PNG)
case("an index is not a page", index([fixed], [good]), None, PNG)
case("the remark is in the solution, which the coin id does not vouch for", coin(1, [[1, b"clvm-uri", b"index", [fixed], [page(PNG)]]]), None, PNG)
case("the puzzle has to run to give the remark", coin([4, (1, [1, b"clvm-uri", b"index", [fixed], [page(PNG)]]), []]), None, PNG)
case("the puzzle is not quoted", coin((2, [[1, b"clvm-uri", b"index", [fixed], [page(PNG)]]])), None, PNG)
case("the remark is not a proper list", coin((1, [(1, (b"clvm-uri", (b"index", ([fixed], ([page(PNG)], b"end")))))])), None, PNG)
case("the opcode has a leading zero", coin(quoted([b"\0\1", b"clvm-uri", b"index", [fixed], [page(PNG)]])), None, PNG)
case("an index without a program", index(), None, PNG)
case("a program without pages", index([], [page(b"x")]), None, b"x")
case("a file that is not a proper list", index([fixed], (page(b"x"), b"end")), None, b"x")
case("a file that is one coin id, and no list", index([fixed], page(b"x")), None, b"x")
case("the first index remark counts, although its file is wrong", coin(quoted([1, b"clvm-uri", b"index", [fixed], b"junk"], [1, b"clvm-uri", b"index", [fixed], [page(b"x")]])), None, b"x")
case("the conditions are not a proper list", coin((1, ([1, b"clvm-uri", b"index", [fixed], [page(b"x")]], b"end"))), None, b"x")
case("the kind in uppercase", coin(quoted([1, b"clvm-uri", b"INDEX", [fixed], [page(b"x")]])), None, b"x")
case("an index that names less than a coin", index([fixed], [b"short"]), None, PNG)
case("a page that holds a list", index([fixed], [page([b"x"])]), None, b"x")
case("a page without bytes", index([fixed], [coin(quoted([1, b"clvm-uri", b"page"]))]), None, b"")
case("seventeen files", index([fixed], *[[page(b"x")]] * 17), None, b"x")
case("a hundred and one pages", index([fixed], [page(b"x")] * 100), None, b"x" * 100)
case("the program returns a list", index([program(1)], [page(b"x")]), None, b"x")
case("the program fails", index([program([8])]), None, b"")
case("the program is not CLVM", index([page(b"\xff")]), None, b"")
case("something follows the program", index([page(b"\x05\x05")], [page(b"x")]), None, b"x")
case("the program is not in its shortest form", index([page(b"\x81\x05")], [page(b"x")]), None, b"x")
for more, start, size in ((1, b"\xc0", 63), (2, b"\xe0\0", 64), (3, b"\xf0\0", 0x2000)):
    said = start + size.to_bytes(1 if more < 3 else 2, "big")
    case(f"a length is written in {more + 1} bytes, but fits in {more}", index([page(b"\xff\1" + said + b"x" * size)]), None, b"x" * size)
case("the program uses back-references", index([page(bytes.fromhex("ff0effff0183616263fffe0580"))]), None, b"abcabc")
case("the operator has a leading zero", index([program([b"\0\5", q([b"a"])])]), None, b"a")
case("the arguments are not a proper list", index([program((16, (q(1), (q(2), 3))))]), None, b"\3")
case("q in ((op) arguments)", index([program([5, ((1, 0), (b"a", 0))])]), None, b"a")
case("too many arguments", index([program([5, q([1]), q([2])])]), None, b"\1")
case("substr with a number of five bytes", index([program([12, q(b"abc"), q(b"\0\0\0\0\1")])]), None, b"bc")
case("ash with a number of five bytes", index([program([22, q(1), q(b"\0\0\0\0\1")])]), None, b"\2")
case("lsh by 65,536", index([program([23, q(0), q(65536)])]), None, b"")
case("division by zero", index([program([19, q(1), q(0)])]), None, b"")
case("the program uses an operator of Chia that is not in the list: coinid", index([program([48, q(bytes(32)), q(bytes(32)), q(1)])]), None, Coin(NOWHERE, NOWHERE, uint64(1)).name())
case("the program uses softfork", index([program([3, [36, q(161), q(0), q(q(0)), q(0)], q(b"n"), q(b"y")])]), None, b"y")
case("the program uses an operator that does not exist", index([program([62, (1, 5)])]), None, b"")
case("the program never ends", index([program([2, (1, [2, 1, 1]), (1, [2, 1, 1])])]), None, b"")

pathlib.Path(__file__).with_name("test-vectors.json").write_text(json.dumps({"coins": coins, "cases": cases}, indent=1) + "\n", encoding="utf8", newline="\n")
print(len(coins), "coins,", len(cases), "cases")
