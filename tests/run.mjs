// {programs, solution, most} in hex -> [cost, result] of each program, or null
import { readFileSync } from "node:fs";
import { hex, parse, run, unhex } from "../js/clvm-uri.js";

const { programs, solution, most } = JSON.parse(readFileSync(0));
const size = (n) => (n < 0x40 ? 0x80 + n : n < 0x2000 ? 0xc000 + n : 0xe00000 + n).toString(16);
const write = (x) => (Array.isArray(x) ? `ff${write(x[0])}${write(x[1])}` : x.length === 1 && x[0] < 0x80 ? hex(x) : size(x.length) + hex(x));
console.log(JSON.stringify(programs.map((program) => {
  try {
    const { value, cost } = run(parse(unhex(program), true), parse(unhex(solution)), most);
    return [cost, write(value)];
  } catch (error) {
    if (error instanceof RangeError || error instanceof TypeError) throw error;      // not an answer, but a mistake in the reader
    return null;
  }
})));
