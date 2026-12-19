#!/usr/bin/env python3
"""Offline tests: decision rules + hash chain tamper detection. No network."""
import copy, json, tempfile, os
from agent import decide, receipt_hash
from verify import verify

def ticker(price=100.0, qvol=5_000_000, bid=99.99, ask=100.01):
    return {"lastPrice": str(price), "quoteVolume": str(qvol),
            "bidPrice": str(bid), "askPrice": str(ask)}

def klines(closes):
    return [[0, "0", "0", "0", str(c), "0", 0, "0"] for c in closes]

up = [90 + i * 0.5 for i in range(40)]          # rising: price>SMA10>SMA30
down = [110 - i * 0.5 for i in range(40)]

d, r, f = decide("BTCUSDT", ticker(up[-1]), klines(up), None)
assert d == "PAPER_LONG", (d, r)
d, r, f = decide("BTCUSDT", ticker(down[-1]), klines(down), None)
assert d == "NO_TRADE" and any("trend" in x for x in r), (d, r)
d, r, f = decide("BTCUSDT", ticker(up[-1], qvol=10), klines(up), None)
assert d == "NO_TRADE" and any("liquidity" in x for x in r), (d, r)
d, r, f = decide("BTCUSDT", None, [], None)
assert d == "NO_TRADE" and f["price"] == "missing", (d, f)
# stop-loss and take-profit on an open paper position
d, _, _ = decide("BTCUSDT", ticker(96.0), klines(up), {"entry_price": 100.0})
assert d == "PAPER_EXIT_STOP", d
d, _, _ = decide("BTCUSDT", ticker(107.0), klines(up), {"entry_price": 100.0})
assert d == "PAPER_EXIT_TAKE_PROFIT", d

# hash chain: build 3 receipts, verify, then tamper and expect failure
rows, prev = [], "GENESIS"
for i in range(1, 4):
    rec = {"seq": i, "symbol": "BTCUSDT", "decision": "NO_TRADE", "prev_hash": prev}
    rec["hash"] = receipt_hash(rec); prev = rec["hash"]; rows.append(rec)
with tempfile.TemporaryDirectory() as td:
    p = os.path.join(td, "r.jsonl")
    open(p, "w").write("\n".join(json.dumps(x) for x in rows))
    assert verify(p) is True
    bad = copy.deepcopy(rows); bad[1]["decision"] = "PAPER_LONG"
    open(p, "w").write("\n".join(json.dumps(x) for x in bad))
    assert verify(p) is False
print("ALL TESTS PASSED")
