#!/bin/bash
# Sketch5: when the process given as $1 (the confirmation queue) has ended, and the board-told leg is complete,
# clean and does not put RC15 wholly below R10: play the fresh 100 pairs of rc15 against rc10 on the twin
# (plan_v12rc15_fresh_def.json) with the day's speed rule.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-127,128-207,212-255
while [ -e /proc/$1 ]; do sleep 20; done
echo "$(date -u +%H:%M:%S) process $1 gone"
python3 - <<'PY'
import json, sys
by = {}
rows = [json.loads(l) for l in open('runs/v12fog-confirm-spar/rows.jsonl')]
bad = sum(1 for r in rows if r.get('failedSide') or r.get('infra'))
for r in rows:
    by.setdefault(r['pair'], {}).setdefault(r['arm'], []).append(float(r['points']))
d = [50 * (sum(a['RC15']) - sum(a['R10'])) for a in by.values() if len(a.get('RC15', [])) == 2 and len(a.get('R10', [])) == 2]
m = sum(d) / max(1, len(d))
se = (sum((x - m) ** 2 for x in d) / max(1, len(d) - 1) / max(1, len(d))) ** .5
print(f'board-told leg: rows {len(rows)}, failures {bad}, pairs {len(d)}')
sys.exit(0 if len(rows) >= 300 and bad == 0 and m + 1.96 * se >= 0 else 1)
PY
[ $? -eq 0 ] || { echo "not started: the board-told leg is incomplete, not clean, or withdraws RC15"; exit 1; }
RUN=runs/v12rc15-fresh-def
if [ -e $RUN ]; then echo "not started: $RUN exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12rc15_fresh_def.json --out $RUN \
   --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus $CPUS > $RUN.log 2>&1 &
PID=$!
echo "runner $PID started $(date -u +%H:%M:%S)"
LOW=0
while kill -0 $PID 2>/dev/null; do
  sleep 300
  kill -0 $PID 2>/dev/null || break
  LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
  N=$(echo "$LINE" | sed -n 's/.*last 10 min: \([0-9]*\) speed.*/\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \([0-9]*\) expansions.*/\1/p')
  if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
  echo "$(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
  if [ "$LOW" -ge 2 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; break; fi
done
wait $PID 2>/dev/null
echo "ended $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
