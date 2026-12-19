#!/usr/bin/env python3
"""Paper-only MEXC agent with verifiable decision receipts.

Reads MEXC *public* market data (no account, no API key, no orders).
Applies transparent rules, writes every decision as a SHA-256 hash-chained
receipt in JSONL so anyone can re-verify the chain later.
Missing data is recorded as "missing", never guessed.
"""
import argparse, hashlib, json, sys, urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://api.mexc.com/api/v3"
RULES_VERSION = "paper-rules-v1"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "MXUSDT"]
# Transparent paper rules (not financial advice, no real orders ever):
MIN_QUOTE_VOLUME_24H = 1_000_000   # liquidity filter, USD
MAX_SPREAD_PCT = 0.10              # bid/ask spread filter, %
FAST, SLOW = 10, 30                # SMA windows on 60m closes
STOP_LOSS_PCT = 3.0                # paper stop from entry
TAKE_PROFIT_PCT = 6.0              # paper take-profit from entry


def fetch(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "paper-agent/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def sma(xs, n):
    return sum(xs[-n:]) / n if len(xs) >= n else None


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def receipt_hash(receipt_without_hash):
    return hashlib.sha256(canonical(receipt_without_hash).encode()).hexdigest()


def decide(symbol, ticker, klines, position):
    """Pure function: inputs -> (decision, reasons, features). Testable offline."""
    closes = [float(k[4]) for k in klines] if klines else []
    price = float(ticker["lastPrice"]) if ticker and ticker.get("lastPrice") else (closes[-1] if closes else None)
    bid = float(ticker["bidPrice"]) if ticker and ticker.get("bidPrice") else None
    ask = float(ticker["askPrice"]) if ticker and ticker.get("askPrice") else None
    qvol = float(ticker["quoteVolume"]) if ticker and ticker.get("quoteVolume") else None
    spread = ((ask - bid) / price * 100) if (bid and ask and price) else None
    fast, slow = sma(closes, FAST), sma(closes, SLOW)
    features = {
        "price": price if price is not None else "missing",
        "sma_fast_10": round(fast, 6) if fast else "missing",
        "sma_slow_30": round(slow, 6) if slow else "missing",
        "quote_volume_24h": qvol if qvol is not None else "missing",
        "spread_pct": round(spread, 6) if spread is not None else "missing",
        "klines_used": len(closes),
    }
    reasons = []
    if price is None or fast is None or slow is None:
        return "NO_TRADE", ["missing market data"], features
    if position:  # paper position open: stop / take-profit first
        entry = position["entry_price"]
        change = (price - entry) / entry * 100
        features["paper_position_change_pct"] = round(change, 4)
        if change <= -STOP_LOSS_PCT:
            return "PAPER_EXIT_STOP", [f"stop hit {change:.2f}% <= -{STOP_LOSS_PCT}%"], features
        if change >= TAKE_PROFIT_PCT:
            return "PAPER_EXIT_TAKE_PROFIT", [f"target hit {change:.2f}% >= {TAKE_PROFIT_PCT}%"], features
        if fast < slow:
            return "PAPER_EXIT_TREND", ["fast SMA below slow SMA"], features
        return "PAPER_HOLD", ["position open, no exit rule triggered"], features
    if qvol is None or qvol < MIN_QUOTE_VOLUME_24H:
        reasons.append(f"liquidity filter: quoteVolume {qvol} < {MIN_QUOTE_VOLUME_24H}")
    if spread is None or spread > MAX_SPREAD_PCT:
        reasons.append(f"spread filter: {spread} > {MAX_SPREAD_PCT}%")
    if not (fast > slow and price > fast):
        reasons.append("trend filter: need price > SMA10 > SMA30")
    if reasons:
        return "NO_TRADE", reasons, features
    return "PAPER_LONG", ["all filters passed: liquidity, spread, price>SMA10>SMA30"], features


def load_chain(path):
    if not Path(path).exists():
        return []
    return [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]


def run(symbols, receipts_path, state_path):
    chain = load_chain(receipts_path)
    prev_hash = chain[-1]["hash"] if chain else "GENESIS"
    seq = len(chain)
    state = json.loads(Path(state_path).read_text()) if Path(state_path).exists() else {"positions": {}}
    new = []
    for symbol in symbols:
        try:
            ticker = fetch(f"/ticker/24hr?symbol={symbol}")
            klines = fetch(f"/klines?symbol={symbol}&interval=60m&limit=50")
            source = f"{BASE}/ticker/24hr?symbol={symbol} + /klines?interval=60m"
        except Exception as e:  # record failure honestly, do not invent data
            ticker, klines, source = None, [], f"missing: fetch failed ({e})"
        position = state["positions"].get(symbol)
        decision, reasons, features = decide(symbol, ticker, klines, position)
        if decision == "PAPER_LONG":
            state["positions"][symbol] = {"entry_price": features["price"],
                                          "opened_seq": seq + 1}
        elif decision.startswith("PAPER_EXIT"):
            state["positions"].pop(symbol, None)
        seq += 1
        receipt = {
            "seq": seq,
            "ts_utc": datetime.now(timezone.utc).isoformat(),
            "symbol": symbol,
            "rules_version": RULES_VERSION,
            "data_source": source,
            "features": features,
            "decision": decision,
            "reasons": reasons,
            "paper_only": True,
            "prev_hash": prev_hash,
        }
        receipt["hash"] = receipt_hash(receipt)
        prev_hash = receipt["hash"]
        new.append(receipt)
        print(f"#{seq} {symbol} price={features['price']} decision={decision} "
              f"hash={receipt['hash'][:16]}... reasons={'; '.join(reasons)}")
    with open(receipts_path, "a") as f:
        for r in new:
            f.write(canonical(r) + "\n")
    Path(state_path).write_text(json.dumps(state, indent=2))
    print(f"Wrote {len(new)} receipts to {receipts_path}; chain head {prev_hash[:16]}...")
    return new


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    ap.add_argument("--receipts", default="receipts.jsonl")
    ap.add_argument("--state", default="state.json")
    a = ap.parse_args()
    run([s.strip() for s in a.symbols.split(",") if s.strip()], a.receipts, a.state)
