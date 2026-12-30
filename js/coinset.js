// Asks coinset.org for spends, for clvm-uri.js. Any other full node's RPC answers the same way.

/** `coinset("testnet11")` for the testnet. A site of your own node goes in `url`. */
export function coinset(network = "mainnet", url = network === "mainnet" ? "https://api.coinset.org" : `https://${network}.api.coinset.org`) {
  const ask = async (what, body) => {
    const reply = await fetch(`${url}/${what}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const answer = await reply.json();
    if (!answer.success) throw new Error(answer.error ?? `${what} failed`);
    return answer;
  };
  return async (id) => {
    const { coin_record: coin } = await ask("get_coin_record_by_name", { name: `0x${id}` });
    if (!coin?.spent_block_index) throw new Error(`coin ${id} is not spent`);
    const { coin_solution: spend } = await ask("get_puzzle_and_solution", { coin_id: `0x${id}`, height: coin.spent_block_index });
    return { parent_coin_info: spend.coin.parent_coin_info, amount: spend.coin.amount, puzzle_reveal: spend.puzzle_reveal };
  };
}
