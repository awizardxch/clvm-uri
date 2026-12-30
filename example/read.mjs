// Prints what a clvm:// URI stands for: node example/read.mjs <uri> [network]
import { draw, parseUri, read } from "../js/clvm-uri.js";
import { coinset } from "../js/coinset.js";

const [uri, network] = process.argv.slice(2), link = parseUri(uri ?? "");
if (!link) {
  console.error("node example/read.mjs clvm://<coin id>/<name> [mainnet or testnet11]");
  process.exit(1);
}
process.stdout.write(draw(await read(coinset(network), link.index), link.name));
