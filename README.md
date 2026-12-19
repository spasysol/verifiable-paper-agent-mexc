# Verifiable Paper Agent on MEXC Public Data

A small paper-trading agent built for the Decentralize AI hackathon (MEXC track:
AI-powered trading / token liquidity / AI agent economies).

It reads **MEXC public market data only** — no account, no API key, no deposit,
no real orders, ever. Every decision it makes is written as a SHA-256
hash-chained receipt, so anyone can check later that the decision log was not
edited after the fact.

## Why

Trading agents are easy to claim and hard to audit. Screenshots can be cropped,
logs can be rewritten, losing trades can quietly disappear. This prototype
takes the opposite approach: the rules are in the open, the inputs are recorded
with each decision, and each receipt hashes the previous one. Change one old
decision and every hash after it breaks.

## Rules (paper-rules-v1, deliberately simple)

For BTCUSDT, ETHUSDT, SOLUSDT, MXUSDT, on 60-minute candles:

- Liquidity filter: 24h quote volume at least $1,000,000
- Spread filter: bid/ask spread at most 0.10%
- Trend filter: price > SMA10 > SMA30
- All pass → `PAPER_LONG` (paper position opened at last price)
- Position open → exit on -3% stop, +6% take-profit, or SMA10 < SMA30
- Anything missing → `NO_TRADE`, and the missing field is recorded as
  `"missing"`, never guessed

Simple on purpose. The point is auditability, not alpha.

## Run it

```bash
python3 agent.py --receipts receipts.jsonl --state state.json
python3 verify.py receipts.jsonl   # recompute the whole hash chain
python3 test_agent.py              # offline rule + tamper tests
```

Python 3 standard library only. Data source:
`https://api.mexc.com/api/v3/ticker/24hr` and `/api/v3/klines` (public).

## Sample run (19 Dec 2026, live data)

See `sample/run-log.txt` and `sample/receipts.jsonl`. First run opened paper
longs on BTC ($47,003.27), ETH ($1,556.37) and SOL ($59.77); MXUSDT was
rejected by the liquidity filter ($908,150.59 24h quote volume, under the
$1,000,000 line) and the trend filter. A second run minutes later held all
three positions. `verify.py` confirms all 8 receipts.

## Limits, stated plainly

- Paper only. No fills, no fees, no slippage model. A paper long is a logged
  opinion, not a trade.
- The hash chain proves the log was not edited after writing. It does not
  prove the agent saw the same prices you would have seen, and it is not
  anchored on-chain yet.
- SMA crossover rules are a baseline, not a strategy anyone should fund.

## Next

- Anchor the daily chain head somewhere public (hash only, no user data)
- Run it on a schedule and publish the receipts, losses included
- Compare rule versions against the same receipt format
