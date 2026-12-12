#!/usr/bin/env python3
"""A bot's own king-check numbers move by move in one game: python king_risk_trace.py METRICS.jsonl [MAXMOVES]."""
import json
import sys

rows = [json.loads(x) for x in open(sys.argv[1]) if x.strip()]
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 8
print('move choice held  boards scanned  riskWhole riskUsed riskBestWhole riskLeast override understated source')
for i, r in enumerate(rows[:limit], 1):
    print(f'{i:3d} {str(r.get("choice")):6s} {str(r.get("heldMove")):6s} {r.get("positions", 0):7d} {r.get("kingScanned", 0):7d} '
          f'{r.get("kingRiskWhole", 0):9.5f} {r.get("kingRiskUsed", 0):8.5f} {r.get("kingRiskBestWhole", 0):9.5f} {r.get("kingRiskLeast", 0):9.5f} '
          f'{str(r.get("kingOverride")):5s} {str(r.get("kingUnderstated")):5s} {r.get("decisionSource", "")}')
