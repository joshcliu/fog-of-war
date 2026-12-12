#!/bin/bash
# Sketch5: when the process given as $1 (the board-told shelter queue) has ended: an eight-game smoke of
# release/v12-rn and, if it is clean (eight rows, no failure), the runner screen against v12-def
# (plan_v12_run_def.json) with the day's speed rule.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-127,128-207,212-255
while [ -e /proc/$1 ]; do sleep 20; done
echo "$(date -u +%H:%M:%S) process $1 gone"
SMOKE=runs/v12-run-smoke
if [ -e $SMOKE ]; then echo "not started: $SMOKE exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12_run_smoke.json --out $SMOKE --lanes 8 --min-lanes 4 --busy-limit 1.01 --allowed-cpus $CPUS > $SMOKE.log 2>&1
LINE=$(python3 src/undo_watch.py $SMOKE 2>/dev/null | grep "rows ")
echo "$(date -u +%H:%M:%S) smoke: $LINE"
python3 -B src/shelter_metric.py $SMOKE 2>&1 | tail -n 8
ROWS=$(wc -l < $SMOKE/rows.jsonl 2>/dev/null || echo 0)
if [ "$ROWS" -ne 8 ] || ! echo "$LINE" | grep -q "failures {}"; then echo "smoke not clean (rows $ROWS): stopping for review"; exit 1; fi
RUN=runs/v12-run-def
if [ -e $RUN ]; then echo "not started: $RUN exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12_run_def.json --out $RUN \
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
