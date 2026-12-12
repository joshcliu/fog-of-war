#!/bin/bash
# Sketch5: rc11 and rc12 zips against the earlier builds, one opponent after another on 62 lanes.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
for name in "$@"; do
  $P -B src/runner.py run --plan src/release/plan_v12rc12_field_$name.json --out runs/v12rc12-field-$name \
     --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus 0-79,84-127,128-207,212-255 > runs/v12rc12-field-$name.log 2>&1
  echo "$name ended $(date -u +%H:%M:%S) rows $(wc -l < runs/v12rc12-field-$name/rows.jsonl)"
done
