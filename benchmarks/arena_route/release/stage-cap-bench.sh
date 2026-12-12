#!/bin/bash
# Sketch5: one arm of release/v12-rc17 on a bench's cases until every case has a row
# (GREEK_GIFT_TALK.md, 2026-12-11 20:5x UTC).
#   usage: stage-cap-bench.sh BENCH_DIR SETS ARM LANES ALLOWED_CPUS [KEY=VALUE ...]
cd /mnt/md0/jcliu/fow-arena-route
PY=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
bench=$1; sets=$2; arm=$3; lanes=$4; cpus=$5; shift 5
env=""; for kv in "$@"; do env="$env --env $kv"; done
total=$(zcat $bench/cases.jsonl.gz | $PY -c "
import sys,json
s=set(sys.argv[1].split(','))
print(sum(1 for l in sys.stdin if json.loads(l)['set'] in s))" $sets)
count() { if [ -f "$1" ]; then wc -l < "$1"; else echo 0; fi; }
for attempt in $(seq 1 12); do
  [ "$(count $bench/$arm/rows.jsonl)" -ge "$total" ] && break
  $PY -B src/replay.py run --cases $bench/cases.jsonl.gz --sets $sets --package release/v12-rc17 --out $bench/$arm $env \
      --lanes $lanes --min-lanes 2 --busy-limit 1.01 --allowed-cpus $cpus >> $bench/$arm.log 2>&1
  sleep 20
done
echo "$arm done: $(count $bench/$arm/rows.jsonl) of $total rows at $(date -u +%H:%M:%S)"
