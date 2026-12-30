// {coins, cases: [{uri, sha256}]} -> the file of each case, in hex, or null
import { readFileSync } from "node:fs";
import { hex, resolve } from "../js/clvm-uri.js";

const { coins, cases } = JSON.parse(readFileSync(0));
const spendOf = async (id) => { if (!coins[id]) throw new Error("no such coin"); return coins[id]; };
const out = [];
for (const { uri, sha256 } of cases) {
  const file = await resolve(spendOf, [uri], sha256);
  out.push(file && hex(file));
}
console.log(JSON.stringify(out));
