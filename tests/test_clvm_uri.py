"""Links to what a program on chain makes."""
import asyncio

import pytest
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import CoinSpend, make_spend
from chia_rs import Coin
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

import clvm_uri
from clvm_uri import LINK, Unreadable, View, index_of, link, publish, read

HOME = bytes32([7] * 32)


def program(text):
    from clvm_tools.binutils import assemble
    return bytes(Program.to(assemble(text)))


def node(spends):
    """Only knows these. A coin that is not there, or not spent, cannot be read."""
    there = {s.coin.name(): s for s in spends}

    async def spend_of(coin_id):
        if coin_id not in there:
            raise Unreadable("not there")
        return there[coin_id]
    return spend_of


def view(spends, index=None):
    return asyncio.run(read(node(spends), index or spends[-1].coin.name()))


def remark(*rows, solution=()):
    puzzle = Program.to((1, list(rows)))
    return make_spend(Coin(HOME, puzzle.get_tree_hash(), uint64(0)), puzzle, Program.to(list(solution)))


def test_what_it_answers():
    """It gets the path and every file, in order, however many pages each took."""
    one, two = b"a" * (clvm_uri.PAGE + 1), b"b" * 5
    spends = publish(HOME, program("(concat 2 (q . \"|\") 5 (q . \"|\") 11)"), one, two)
    assert len(spends) == 1 + 2 + 1 + 1 and all(s.coin.parent_coin_info == HOME and s.coin.amount == 0 for s in spends)
    assert view(spends).draw("any-name.at_all") == b"any-name.at_all|" + one + b"|" + two
    assert view(publish(HOME, program("2"))).draw("only-a-program") == b"only-a-program"


def test_the_same_page_twice_is_published_once():
    spends = publish(HOME, program("(concat 5 11)"), b"same", b"same")
    assert len(spends) == 3 and view(spends).draw("") == b"samesame"


def test_links():
    beginning = link(HOME)
    assert beginning == "clvm://" + "07" * 32 + "/" and index_of(beginning) == HOME
    for other in (beginning + "x", beginning[:-1], beginning.replace("clvm", "https"), beginning.replace("07", "7"), "clvm://" + "AB" * 32 + "/", ""):
        assert index_of(other) is None
    assert LINK.fullmatch(beginning + "7-1234567-89.svg")[2] == "7-1234567-89.svg"
    for name in ("a/b", "a?b", "a#b", "a%20b", "a b", "ü"):                  # what other programs would take apart, or write in another way
        assert LINK.fullmatch(beginning + name) is None


def test_what_is_there_need_not_be_a_program():
    good = publish(HOME, program("2"), b"file")
    page = good[0].coin.name()
    index = lambda *files: remark([1, b"clvm-uri", b"index", *files])
    for bad in (good[0],                                                     # a page is no index
                remark([1, b"other", b"index", [page]]), remark([1, b"clvm-uri", b"index2", [page]]), remark([51, HOME, 1]),
                index(), index([b"short"]), index([[page]]), index(b"no list"), index([page, HOME]),
                index([good[-1].coin.name()]),                               # an index is no page
                index([page] * (clvm_uri.MOST_PAGES + 1)), index([page], *[[]] * (clvm_uri.MOST_FILES + 1)),
                index([page], 5)):
        with pytest.raises(Unreadable):
            view([*good, bad], bad.coin.name())
    unended = index([page], (page, 5))                                  # good coins, in a list that does not end as one
    with pytest.raises(Unreadable, match="does not name coins"):
        view([*good, unended], unended.coin.name())
    most = index([page], *[[]] * clvm_uri.MOST_FILES)
    assert len(view([*good, most], most.coin.name()).files) == clvm_uri.MOST_FILES
    unquoted = Program.to((2, [[1, b"clvm-uri", b"index", [page]]]))         # it would say so, if it were quoted
    for puzzle in (unquoted, Program.to([8]), Program.to(5), Program.to((1, 5)), Program.to((1, [5, (1, 2)]))):
        with pytest.raises(Unreadable, match="is no index"):
            view([make_spend(Coin(HOME, puzzle.get_tree_hash(), uint64(0)), puzzle, Program.to([]))])
    with pytest.raises(Unreadable, match="not there"):
        view(good[:-2] + good[-1:])


def test_other_remarks_beside_it_do_not_matter():
    """The same coin can do something else as well."""
    good = publish(HOME, program("2"))
    beside = remark([1], [1, b"hello"], [1, b"clvm-uri"], [51, HOME, 0], [1, b"clvm-uri", b"index", [good[0].coin.name()]], [1, b"clvm-uri", b"index", []])
    assert view([*good, beside], beside.coin.name()).draw("x") == b"x"


def test_what_a_solution_says_does_not_count():
    """The coin id says nothing about it, so whoever is asked could answer with another."""
    page = publish(HOME, program("2"))[0]
    puzzle = Program.to(1)
    said = make_spend(Coin(HOME, puzzle.get_tree_hash(), uint64(1)), puzzle, Program.to([[1, b"clvm-uri", b"index", [page.coin.name()]]]))
    with pytest.raises(Unreadable, match="is no index"):
        view([page, said])


def test_a_node_cannot_answer_with_something_else():
    """Not with another coin that says it well, nor with another puzzle for the right coin."""
    good, evil = publish(HOME, program("2")), publish(HOME, program("(q . \"EVIL\")"))
    for place in (0, -1):
        asked = good[place].coin.name()
        for lie in (evil[place], CoinSpend(good[place].coin, evil[place].puzzle_reveal, evil[place].solution)):
            async def lying(coin_id, lie=lie):
                return lie if coin_id == asked else await node(good)(coin_id)
            with pytest.raises(Unreadable, match="this is not coin"):
                asyncio.run(read(lying, good[-1].coin.name()))
    assert view(good).draw("x") == b"x" and view(evil).draw("x") == b"EVIL"


def test_a_stranger_cannot_make_it_work_forever(monkeypatch):
    with pytest.raises(Unreadable, match="costs too much"):
        View(program("(a (q 2 2 (c 2 ())) (c (q 2 2 (c 2 ())) ()))"), ()).draw("x")            # it calls itself
    with pytest.raises(Unreadable, match="no program"):
        View(b"\xff", ()).draw("x")                                                             # and this is no program
    with pytest.raises(Unreadable, match="a list"):
        View(program("(c 2 ())"), ()).draw("x")
    monkeypatch.setattr(clvm_uri, "MOST_BYTES", 10)
    with pytest.raises(Unreadable, match="too many"):
        view(publish(HOME, program("2"), b"0123456789"))
