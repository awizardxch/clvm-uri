# clvm-uri

Files for NFTs that live on the Chia blockchain, or are made by a program there.

```
clvm://<coin id>/<name>
```

An NFT has the hash of its picture and metadata, but the files themselves are on somebody's server. When that goes away, the hash proves which picture is gone, and nothing can bring it back. With a `clvm://` URI next to the others, the file can always be made again from the chain, by anyone, with any full node.

<img src="example/42.svg" width="200" alt="Eight overlapping circles in different colors">

This picture is `42.svg` of the [example](example/dots.clsp). One program of about 1 KB makes every picture of that collection, and the metadata.

> **Status: draft.** The format is proposed as a [CHIP](https://github.com/Chia-Network/chips/pull/239) and can still change. Please don't use it for NFTs on mainnet yet.

## How it works

The coin is an index. It names other coins, whose puzzles hold the bytes of a CLVM program and its files:

| Kind | A remark in the puzzle of a spent coin |
| :--- | :--- |
| index | `(1 "clvm-uri" "index" PROGRAM FILE ...)`, where `PROGRAM` and each `FILE` is a list of coin ids |
| page | `(1 "clvm-uri" "page" BYTES)` |

1. The bytes of the pages, one after another, are the program and the files.
2. The program runs with the solution `(name file ...)`. The atom that it returns is the file.
3. The file counts only if its SHA-256 is the one in the NFT.

A collection can have one program that makes thousands of pictures, or the program `5`, which returns a fixed file.

**It can be trusted whoever answers.** A coin id is a hash of the coin's puzzle, so no node can make up the content. The puzzle has to be `(q . conditions)`, and is read without running it.

**It can be opened without being asked.** Anyone can send an NFT, so there are limits, which are the same for every reader: 100 pages, 16 files, 16 MiB, and a cost of 100,000,000 for a run. Programs can use only a fixed list of operators at fixed costs, without signatures, curves or `softfork`. So a file that works today still works after consensus adds operators or changes what they cost.

It needs no change to consensus, and no new puzzle.

## What's here

| | |
| :--- | :--- |
| [`js/clvm-uri.js`](js/clvm-uri.js) | A reader without dependencies, for browsers and Node |
| [`js/coinset.js`](js/coinset.js) | Gets the coins for it from coinset.org or your own node |
| [`python/clvm_uri.py`](python/clvm_uri.py) | A reader and publisher, which uses chia-blockchain for coins |
| [`example/`](example) | A small generative collection in Chialisp |
| [`test-vectors/`](test-vectors) | 93 URIs, and what each stands for |

Both readers run programs themselves, and don't use Chia's CLVM. A third one, in Rust, is [proposed for the Sage wallet](https://github.com/xch-dev/sage/pull/1162).

## Try it

The example is published on testnet11, in block 5,165,426. With Node 22 and nothing else:

```
node example/read.mjs clvm://ef012db41a84f618e174c9b086be18e3f8ee558ce9b216ee7f32b6a2a3ef8d3d/42.svg testnet11 > 42.svg
```

Any other number works too, and `42.json` is the metadata. The coins hold 1,145 bytes, which make all of the pictures.

## Reading

```js
import { resolve } from "./js/clvm-uri.js";
import { coinset } from "./js/coinset.js";

const bytes = await resolve(coinset("mainnet"), nft.data_uris, nft.data_hash);   // or null
```

A picture from the chain deserves no more trust than one from a website. Show SVGs in an `<img>`, where scripts don't run and nothing else is loaded.

## Publishing

```python
import clvm_uri

spends = clvm_uri.publish(parent, program, *files)     # the index comes last
beginning = clvm_uri.link(spends[-1].coin.name())      # clvm://<coin id>/
```

`parent` is the id of a coin that you spend to create all of these coins, which hold 0 mojos and need no signature. Large files take several transactions, since a page of 210,000 bytes takes about a quarter of a block. Try every name that you'll use before you publish, because it can't be changed or taken back. Wait until the index is deep enough, and read a few files from the chain before you mint NFTs with it.

[`tests/test_example.py`](tests/test_example.py) does all of it on Chia's simulator.

To see what the example makes:

```
python example/dots.py 42.svg
```

## Tests

They need Python 3.11 and Node 22.

```
pip install -r requirements.txt
python -m pytest
```

* Both readers give the right result for all test vectors: each limit on both sides, malformed URIs and coins, programs that never end, and more.
* Random programs give the same result, at the same cost, in both readers and in Chia's own CLVM.
* The example is published on the simulator and read back by both readers.

If you write a reader, please check it against [`test-vectors.json`](test-vectors/test-vectors.json). It has the coins by id, and for each case the URI, the SHA-256 that an NFT would have, and the file in hex, or `null` if there's none.

## License

[MIT](LICENSE)
