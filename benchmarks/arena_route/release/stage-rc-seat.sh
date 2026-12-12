#!/bin/bash
# Sketch5: replay one package as it is on a bench's cases until every case has a row
# (GREEK_GIFT_TALK.md, 2026-12-11 20:1x UTC; stage-seat.sh with the package as an argument).
#   usage: stage-rc-seat.sh BENCH_DIR ARM PACKAGE LANES ALLOWED_CPUS
cd /mnt/md0/jcliu/fow-arena-route
PY=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
bench=$1; arm=$2; pkg=$3; lanes=$4; cpus=$5
total=$(zcat $bench/cases.jsonl.gz | wc -l)
count() { if [ -f "$1" ]; then wc -l < "$1"; else echo 0; fi; }
for attempt in $(seq 1 12); do
  [ "$(count $bench/$arm/rows.jsonl)" -ge "$total" ] && break
  $PY -B src/replay.py run --cases $bench/cases.jsonl.gz --sets turn,control --package $pkg --out $bench/$arm \
      --lanes $lanes --min-lanes 2 --busy-limit 1.01 --allowed-cpus $cpus >> $bench/$arm.log 2>&1
  sleep 20
done
echo "$arm done: $(count $bench/$arm/rows.jsonl) of $total rows at $(date -u +%H:%M:%S)"
