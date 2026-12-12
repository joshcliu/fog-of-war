#!/bin/bash
# Sketch5: when the process given as $1 (the board-told shelter queue) has ended: build and package worker fast91
# (no scored game is playing then), an eight-game smoke and, if clean, the fog screen against v12-def
# (plan_v12_fog_def.json) with the day's speed rule. If fast91 does not build, the runner screen registered
# before it (src/queue-run.sh, worker fast90) is played instead.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-127,128-207,212-255
while [ -e /proc/$1 ]; do sleep 20; done
echo "$(date -u +%H:%M:%S) process $1 gone"
bash src/build-fast91.sh 100-123 2>&1 | tail -n 3
if [ -x v7-fast91/bin/brain ] && [ ! -e release/v12-fg ]; then
  $P -B src/release/package.py /mnt/md0/jcliu/fow-arena-route v12-fg v7-fast91 sf-fast-sse2 3 src/release/settings_v12_rc11.json 2>&1 | tail -n 3
fi
if [ ! -e release/v12-fg.zip ]; then
  echo "$(date -u +%H:%M:%S) fast91 not built or not packaged: playing the runner screen as registered"
  bash src/queue-run.sh 0 >> runs/queue-run.log 2>&1
  exit 1
fi
echo "$(date -u +%H:%M:%S) fast91 packaged"
SMOKE=runs/v12-fog-smoke
if [ -e $SMOKE ]; then echo "not started: $SMOKE exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12_fog_smoke.json --out $SMOKE --lanes 8 --min-lanes 4 --busy-limit 1.01 --allowed-cpus $CPUS > $SMOKE.log 2>&1
LINE=$(python3 src/undo_watch.py $SMOKE 2>/dev/null | grep "rows ")
echo "$(date -u +%H:%M:%S) smoke: $LINE"
python3 -B src/shelter_metric.py $SMOKE 2>&1 | tail -n 8
ROWS=$(wc -l < $SMOKE/rows.jsonl 2>/dev/null || echo 0)
if [ "$ROWS" -ne 8 ] || ! echo "$LINE" | grep -q "failures {}"; then echo "smoke not clean (rows $ROWS): stopping for review"; exit 1; fi
RUN=runs/v12-fog-def
if [ -e $RUN ]; then echo "not started: $RUN exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12_fog_def.json --out $RUN \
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
