#!/usr/bin/env python3
"""Verify a receipts.jsonl hash chain. Exit 1 on any tampering/gap."""
import json, sys
from agent import receipt_hash

def verify(path):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    prev, ok = "GENESIS", True
    for i, r in enumerate(rows, 1):
        h = r.pop("hash", None)
        if r.get("seq") != i:
            print(f"FAIL seq gap at line {i}: seq={r.get('seq')}"); ok = False
        if r.get("prev_hash") != prev:
            print(f"FAIL prev_hash mismatch at seq {i}"); ok = False
        if receipt_hash(r) != h:
            print(f"FAIL hash mismatch at seq {i} (tampered or corrupted)"); ok = False
        prev = h
    print(f"{'OK' if ok else 'INVALID'}: {len(rows)} receipts, head={str(prev)[:16]}...")
    return ok

if __name__ == "__main__":
    sys.exit(0 if verify(sys.argv[1] if len(sys.argv) > 1 else "receipts.jsonl") else 1)
