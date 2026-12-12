#!/bin/bash
# Sketch5: start the recipe's fresh sparring check (plan_v12rc12_spar2.json) once the tail screen has ended clean.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
while kill -0 "$1" 2>/dev/null; do sleep 20; done
ROWS=$(wc -l < runs/v12-tail-def/rows.jsonl)
BAD=$(python3 -c "import json;print(sum(1 for l in open('runs/v12-tail-def/rows.jsonl') if json.loads(l).get('failedSide') or json.loads(l).get('infra')))")
echo "tail screen ended $(date -u +%H:%M:%S) rows $ROWS rows with a failure mark $BAD"
if [ "$ROWS" -ne 900 ] || [ "$BAD" -ne 0 ]; then echo "not started: the tail screen is short of 900 rows or has a failure"; exit 1; fi
if [ -e runs/v12rc12-spar2 ]; then echo "not started: runs/v12rc12-spar2 exists"; exit 1; fi
$P -B src/runner_spar.py run --plan src/release/plan_v12rc12_spar2.json --out runs/v12rc12-spar2 \
   --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus 0-79,84-127,128-207,212-255 > runs/v12rc12-spar2.log 2>&1
echo "spar2 ended $(date -u +%H:%M:%S) rows $(wc -l < runs/v12rc12-spar2/rows.jsonl)"
