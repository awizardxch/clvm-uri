"""A small collection that lives on chain: its pictures and metadata come from one program, dots.clsp.

    python example/dots.py 42.svg            print a file, as a reader would make it
    python example/dots.py --build           compile dots.clsp again

To publish it, spend the coins that `spends` gives. tests/test_example.py does that on Chia's simulator.
"""
import pathlib
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "python"))
import clvm_uri

PROGRAM = HERE / "dots.clsp.hex"
FILES = [(HERE / "head.svg").read_bytes()]


def compiled() -> str:
    from clvm_tools_rs import compile_clvm
    with tempfile.TemporaryDirectory() as folder:
        out = pathlib.Path(folder, "dots.hex")
        compile_clvm(str(HERE / "dots.clsp"), str(out), [str(HERE)])
        return out.read_text().strip()


def program() -> bytes:
    return bytes.fromhex(PROGRAM.read_text())


def view() -> clvm_uri.View:
    return clvm_uri.View(program(), tuple(FILES))


def spends(parent) -> list:
    """What puts the collection on chain, the index last. `parent` is the id of a coin that creates all of these coins."""
    return clvm_uri.publish(parent, program(), *FILES)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if sys.argv[1] == "--build":
        PROGRAM.write_text(compiled() + "\n", newline="\n")
    else:
        sys.stdout.buffer.write(view().draw(sys.argv[1]) + b"\n")
