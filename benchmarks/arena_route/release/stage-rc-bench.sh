#!/bin/bash
# Sketch5: rc10, rc17 and rc18 packages as they are on the turn bench (GREEK_GIFT_TALK.md, 2026-12-11 19:2x UTC).
#   usage: stage-rc-bench.sh ARM PACKAGE LANES ALLOWED_CPUS
cd /mnt/md0/jcliu/fow-arena-route
PY=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
arm=$1; pkg=$2
total=$(zcat runs/turn-bench/cases.jsonl.gz | wc -l)
have() { [ -f runs/turn-bench/$arm/rows.jsonl ] && wc -l < runs/turn-bench/$arm/rows.jsonl || echo 0; }
for attempt in $(seq 1 30); do
  [ "$(have)" -ge "$total" ] && break
  $PY -B src/replay.py run --cases runs/turn-bench/cases.jsonl.gz --sets turn,control --package $pkg --out runs/turn-bench/$arm \
      --lanes $3 --min-lanes 2 --busy-limit 1.01 --allowed-cpus $4 >> runs/turn-bench/$arm.log 2>&1
  sleep 20
done
echo "$arm done: $(have) of $total rows at $(date -u +%H:%M)"
