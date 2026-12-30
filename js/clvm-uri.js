// Reads clvm:// URIs: files that a program on the Chia blockchain makes. No dependencies. Works in browsers and in Node.
//
//   import { resolve } from "./clvm-uri.js";
//   import { coinset } from "./coinset.js";
//   const bytes = await resolve(coinset(), nft.data_uris, nft.data_hash);      // or null
//
// The README describes the format. Whoever answers for a coin isn't trusted: everything is checked against the coin id in the URI.

const LINK = /^clvm:\/\/([0-9a-f]{64})\/([A-Za-z0-9._~-]*)$/;
export const MOST_PAGES = 100;                      // of all the files together
export const MOST_BYTES = 16 * 1024 * 1024;         // of all the files together
export const MOST_FILES = 16;                       // besides the program
export const MOST_COST = 100_000_000;               // of a run

// ------------------------------------------------------------------ bytes and hashes

export const hex = (b) => Array.from(b, (v) => v.toString(16).padStart(2, "0")).join("");
export const unhex = (s) => {
  s = s.replace(/^0x/, "");
  if (s.length % 2 || /[^0-9a-f]/i.test(s)) throw new Error("not hex");
  return Uint8Array.from({ length: s.length / 2 }, (_, i) => parseInt(s.slice(2 * i, 2 * i + 2), 16));
};
const text = (s) => new TextEncoder().encode(s), NIL = new Uint8Array(0), ONE = Uint8Array.of(1), TWO = Uint8Array.of(2);
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const fail = (why) => { throw new Error(why); };

const primes = [];
for (let n = 2; primes.length < 64; n++) if (primes.every((p) => n % p)) primes.push(n);
const part = (x) => ((x - Math.floor(x)) * 2 ** 32) | 0;
const K = primes.map((p) => part(Math.cbrt(p)));
const START = primes.slice(0, 8).map((p) => part(Math.sqrt(p)));

export function sha256(data) {
  const size = data.length, all = new Uint8Array(((size + 72) >> 6) << 6), view = new DataView(all.buffer);
  all.set(data);
  all[size] = 128;
  view.setUint32(all.length - 8, Math.floor(size / 2 ** 29));
  view.setUint32(all.length - 4, (size * 8) >>> 0);
  const state = Int32Array.from(START), w = new Int32Array(64), turn = (x, n) => (x >>> n) | (x << (32 - n));
  for (let at = 0; at < all.length; at += 64) {
    for (let i = 0; i < 64; i++) {
      if (i < 16) { w[i] = view.getInt32(at + 4 * i); continue; }
      const p = w[i - 15], q = w[i - 2];
      w[i] = w[i - 16] + w[i - 7] + (turn(p, 7) ^ turn(p, 18) ^ (p >>> 3)) + (turn(q, 17) ^ turn(q, 19) ^ (q >>> 10));
    }
    let [a, b, c, d, e, f, g, h] = state;
    for (let i = 0; i < 64; i++) {
      const x = (h + (turn(e, 6) ^ turn(e, 11) ^ turn(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
      const y = ((turn(a, 2) ^ turn(a, 13) ^ turn(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      h = g; g = f; f = e; e = (d + x) | 0; d = c; c = b; b = a; a = (x + y) | 0;
    }
    [a, b, c, d, e, f, g, h].forEach((v, i) => { state[i] += v; });
  }
  const out = new DataView(new ArrayBuffer(32));
  state.forEach((v, i) => out.setInt32(4 * i, v));
  return new Uint8Array(out.buffer);
}

// ------------------------------------------------------------------ CLVM: an atom is bytes, a pair is [first, rest]

const isPair = Array.isArray;
/** What these bytes are, without back-references. A program counts only in its shortest form (`strict`), so that it's written in one way. */
export function parse(bytes, strict = false) {
  const open = [];                           // pairs that lack their second half
  for (let at = 0; ;) {
    const first = bytes[at++];
    if (first === 0xff) { open.push([]); continue; }
    let node, more = first < 0x80 ? -1 : first < 0xc0 ? 0 : first < 0xe0 ? 1 : first < 0xf0 ? 2 : first < 0xf8 ? 3 : fail("this is no CLVM");
    if (more < 0) node = bytes.subarray(at - 1, at);
    else {
      let size = first & (0x3f >> more);
      const least = [0, 0x40, 0x2000, 0x100000][more];
      while (more-- > 0) size = size * 256 + bytes[at++];
      if (!(at + size <= bytes.length)) fail("it is cut short");
      if (strict && (size < least || (size === 1 && bytes[at] < 0x80))) fail("it is not in its shortest form");
      node = bytes.subarray(at, (at += size));
    }
    while (open.length && open.at(-1).length) node = [open.pop()[0], node];
    if (open.length) open.at(-1).push(node);
    else return at === bytes.length ? node : fail("something follows it");
  }
}

export function treeHash(node) {
  const todo = [node], done = [];
  while (todo.length) {
    const next = todo.pop();
    if (next === null) done.push(sha256(glue([TWO, done.pop(), done.pop()])));      // the first of the two was finished last
    else if (isPair(next)) todo.push(null, next[0], next[1]);
    else done.push(sha256(glue([ONE, next])));
  }
  return done[0];
}
const list = (node) => {                     // null if it does not end as one
  const out = [];
  for (; isPair(node); node = node[1]) out.push(node[0]);
  return node.length ? null : out;
};

const HEX = Array.from({ length: 256 }, (_, i) => i.toString(16).padStart(2, "0"));
const atom = (x) => (isPair(x) ? fail("a list where bytes belong") : x);
const pair = (x) => (isPair(x) ? x : fail("bytes where a list belongs"));
const number = (b) => {
  let digits = "0x0";
  for (const v of atom(b)) digits += HEX[v];
  return BigInt.asIntN(8 * b.length, BigInt(digits));
};
const digits = (n) => { const s = n.toString(16); return s.length % 2 ? `0${s}` : s; };
const bytes = (n) => {
  if (n === 0n) return NIL;
  const s = digits(n < 0n ? ~n : n), out = unhex(s[0] > "7" ? `00${s}` : s);
  return n < 0n ? out.map((v) => ~v) : out;
};
const size = (n) => (n === 0n ? 0 : digits(n < 0n ? -n : n).length / 2);           // without its sign
const truth = (yes) => (yes ? Uint8Array.of(1) : NIL);
const given = (args, n) => (args.length === n ? args : fail("wrong number of arguments"));
const small = (b) => (atom(b).length > 4 ? fail("a number that is too long") : Number(number(b)));
const total = (args) => args.reduce((n, a) => n + atom(a).length, 0);
const floor = (a, b) => {
  if (b === 0n) fail("division by zero");
  const q = a / b, r = a % b;
  return r !== 0n && (r < 0n) !== (b < 0n) ? [q - 1n, r + b] : [q, r];
};
const greater = (a, b) => {
  for (let i = 0; i < a.length && i < b.length; i++) if (a[i] !== b[i]) return a[i] > b[i];
  return a.length > b.length;
};
function glue(args) {
  const out = new Uint8Array(total(args));
  let at = 0;
  for (const a of args) { out.set(a, at); at += a.length; }
  return out;
}
// Each pays before it works, what CLVM asks for it: so much, so much for each argument, and so much for each of their bytes.
const priced = (count, base, each, byte, work) => (args, pay) => {
  if (count !== null) given(args, count);
  pay(base + each * args.length + (byte && byte * total(args)));
  return work(args, pay);
};
const fresh = (n, pay) => { const out = bytes(n); pay(10 * out.length); return out; };
const sums = (base, each, work) => priced(null, base, each, 3, (args, pay) => fresh(work(args.map(number)), pay));
const LONGEST = 1024;                        // bytes of a number to multiply or divide. Time grows faster than cost with longer ones
const short = (args) => (args.some((a) => atom(a).length > LONGEST) ? fail("a number that is too long") : args.map(number));
const divided = (base, byte, pick) => priced(2, base, 0, byte, (args, pay) => pick(floor(...short(args)), pay));
const shift = (base, from) => (args, pay) => {
  const [value, by] = given(args, 2), many = small(by);
  if (Math.abs(many) > 65535) fail("shifted too far");
  pay(base + 3 * atom(value).length);
  const n = from(value), out = many >= 0 ? n << BigInt(many) : n >> BigInt(-many);
  pay(3 * size(out));
  return fresh(out, pay);
};
const OPS = {
  3: priced(3, 33, 0, 0, ([test, yes, no]) => (isPair(test) || test.length ? yes : no)),
  4: priced(2, 50, 0, 0, ([first, rest]) => [first, rest]),
  5: priced(1, 30, 0, 0, ([x]) => pair(x)[0]),
  6: priced(1, 30, 0, 0, ([x]) => pair(x)[1]),
  7: priced(1, 19, 0, 0, ([x]) => truth(isPair(x))),
  9: priced(2, 117, 0, 1, ([a, b]) => truth(same(a, b))),
  10: priced(2, 117, 0, 1, ([a, b]) => truth(greater(a, b))),
  11: priced(null, 87, 134, 2, (args, pay) => { pay(320); return sha256(glue(args)); }),
  12: (args, pay) => {
    if (args.length < 2 || args.length > 3) fail("wrong number of arguments");
    pay(1);
    const all = atom(args[0]), from = small(args[1]), to = args.length > 2 ? small(args[2]) : all.length;
    return from < 0 || to < from || to > all.length ? fail("no such part") : all.subarray(from, to);
  },
  13: priced(1, 173, 0, 1, ([x], pay) => fresh(BigInt(x.length), pay)),
  14: priced(null, 142, 135, 13, glue),
  16: sums(99, 320, (all) => all.reduce((a, b) => a + b, 0n)),
  17: sums(99, 320, (all) => (all.length ? all.reduce((a, b) => a - b) : 0n)),
  18: (args, pay) => {
    pay(92);
    const all = short(args);
    let out = all.length ? all[0] : 1n, long = all.length && args[0].length;
    for (let i = 1; i < all.length; i++) {
      pay(885 + 6 * (long + args[i].length) + Math.floor((long * args[i].length) / 128));
      out *= all[i];
      long = size(out);
    }
    return fresh(out, pay);
  },
  19: divided(988, 4, ([q], pay) => fresh(q, pay)),
  20: divided(1116, 6, (both, pay) => both.map((n) => fresh(n, pay))),
  21: priced(2, 498, 0, 2, ([a, b]) => truth(number(a) > number(b))),
  22: shift(596, number),
  23: shift(277, (b) => BigInt.asUintN(8 * b.length, number(b))),
  24: sums(100, 264, (all) => all.reduce((a, b) => a & b, -1n)),
  25: sums(100, 264, (all) => all.reduce((a, b) => a | b, 0n)),
  26: sums(100, 264, (all) => all.reduce((a, b) => a ^ b, 0n)),
  27: priced(1, 331, 0, 3, ([x], pay) => fresh(~number(x), pay)),
  32: priced(1, 200, 0, 0, ([x]) => truth(!isPair(x) && !x.length)),
  33: priced(null, 200, 300, 0, (args) => truth(args.some((a) => isPair(a) || a.length))),
  34: priced(null, 200, 300, 0, (args) => truth(args.every((a) => isPair(a) || a.length))),
  61: divided(988, 4, ([, r], pay) => fresh(r, pay)),
};
function look(path, env, pay) {
  let at = path.length - 1, zeros = 0;
  while (zeros < path.length && !path[zeros]) zeros++;
  const top = zeros === path.length ? 0 : 8 * (path.length - zeros) - Math.clz32(path[zeros]) + 24 - 1;    // the highest bit ends the path
  pay(44 + 4 * zeros + 4 * top);
  if (zeros === path.length) return NIL;
  for (let bit = 0; bit < top; bit++) {
    env = pair(env)[(path[at] >> (bit & 7)) & 1];
    if ((bit & 7) === 7) at--;
  }
  return env;
}
const code = (op) => (!isPair(op) && op.length === 1 ? op[0] : -1);
/** What a CLVM program returns, and its cost. It knows the operators that a link's program may have, and no signatures or curves. */
export function run(node, where, most = MOST_COST) {
  const waiting = [];                        // operators whose arguments are being worked out
  let cost = 0, value, call = null;
  const pay = (n) => { if ((cost += n) > most) fail("it costs too much"); };
  for (;;) {
    value = undefined;
    if (!isPair(node)) value = look(node, where, pay);
    else if (isPair(node[0])) {              // ((op) args): the arguments as they are
      const [op, end] = node[0], args = [];
      if (isPair(op) || isPair(end)) fail("a list where an operator belongs");
      pay(90);
      for (let left = node[1]; isPair(left); left = left[1]) args.push(left[0]);
      call = { op, args };
    } else if (code(node[0]) === 1) { pay(20); value = node[1]; }
    else { pay(1); waiting.push({ op: node[0], left: node[1], where, args: [] }); }
    for (;;) {                               // give it to the operator that waits for it, and work that out once it has them all
      if (!call) {
        const last = waiting.at(-1);
        if (value !== undefined) { if (!last) return { value, cost }; last.args.push(value); }
        if (isPair(last.left)) { [node, last.left] = last.left; where = last.where; break; }
        if (last.left.length) fail("arguments that are no list");
        call = waiting.pop();
      }
      const op = code(call.op), args = call.args;
      call = null;
      if (op === 2) { [node, where] = given(args, 2); pay(90); break; }
      value = (Object.hasOwn(OPS, op) ? OPS[op] : fail("an operator it does not know"))(args, pay);
    }
  }
}

// ------------------------------------------------------------------ reading it from the chain

/** What a coin's remark says. Only its puzzle counts, since the coin id vouches for nothing else, and it is read without running it. */
function said(id, spend, kind) {
  const puzzle = parse(unhex(spend.puzzle_reveal));
  if (hex(sha256(glue([unhex(spend.parent_coin_info), treeHash(puzzle), bytes(BigInt(spend.amount))]))) !== id) fail(`this is not coin ${id}`);
  const quoted = isPair(puzzle) && !isPair(puzzle[0]) && same(puzzle[0], ONE) ? list(puzzle[1]) : null;
  for (const condition of quoted ?? []) {
    const parts = isPair(condition) ? list(condition) : null;
    if (parts?.length >= 3 && [ONE, text("clvm-uri"), text(kind)].every((want, i) => !isPair(parts[i]) && same(parts[i], want))) return parts.slice(3);
  }
  return fail(`coin ${id} is no ${kind}`);
}

/** {index, name}, or null if it is any other URI, or not written in the one way. */
export function parseUri(uri) {
  const [, index, name] = LINK.exec(uri) ?? [];
  return index ? { index, name } : null;
}

/**
 * The program and the files that an index coin names. They never change, so keep them: all URIs that begin alike have the same.
 * `spendOf(coin id)` gives {parent_coin_info, amount, puzzle_reveal} of a spent coin, in hex, or throws.
 */
export async function read(spendOf, index) {
  const files = said(index, await spendOf(index), "index").map((file) => list(file)?.map((id) => (isPair(id) ? "" : hex(id))));
  const pages = files.flat();
  if (!files.length || pages.some((id) => id?.length !== 64)) fail("the index does not name coins");
  if (files.length > 1 + MOST_FILES || pages.length > MOST_PAGES) fail("too many pages or files");
  const got = new Map();
  let size = 0;
  for (const id of pages) {                  // a page is asked for once, however often it is named
    if (!got.has(id)) got.set(id, atom(said(id, await spendOf(id), "page")[0] ?? []));
    if ((size += got.get(id).length) > MOST_BYTES) fail("too many bytes");
  }
  const [program, ...rest] = files.map((ids) => glue(ids.map((id) => got.get(id))));
  return { program: parse(program, true), files: rest };
}

/** The file with this name. It counts only if its SHA-256 is the one that came with the URI. */
export const draw = ({ program, files }, name) => atom(run(program, [text(name), files.reduceRight((after, one) => [one, after], NIL)]).value);

/** The file with this SHA-256 (hex) that one of `uris` stands for, or null. Pass a Map as `views` to keep what was read. */
export async function resolve(spendOf, uris, hash, views = new Map()) {
  for (const uri of uris) {
    const link = parseUri(uri);
    if (!link) continue;
    try {
      if (!views.has(link.index)) views.set(link.index, await read(spendOf, link.index));
      const file = draw(views.get(link.index), link.name);
      if (hex(sha256(file)) === hash.replace(/^0x/, "").toLowerCase()) return file;
    } catch { /* this one leads nowhere: try the next */ }
  }
  return null;
}
