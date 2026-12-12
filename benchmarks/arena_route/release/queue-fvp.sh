#!/bin/bash
# Sketch5: fresh pairs of the learned leaf values without fog terms (FVP) against rc15, on the twin. Waits for my model-mix
# runner (process id $1), plays on its 12 lanes, and goes on on 60 once the other agent's run (process ids $2 and $3) is over.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=100-123,228-251
ALL=0-79,84-123,128-207,212-251
RUN=runs/v12fv-fresh
while [ -e /proc/$1 ]; do sleep 15; done
echo "model-mix runner gone $(date -u +%H:%M:%S), rows $(wc -l < runs/v12mix-def/rows.jsonl)"
others() { [ -e /proc/$1 ] || [ -e /proc/$2 ] || pgrep -u jcliu -f "runner.*run --plan" -a | grep -v v12fv-fresh | grep -q .; }
quiet() { L=$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1); ! others $1 $2 && [ "$L" -lt 85 ]; }
WIDE=0; TRY=0
[ -e $RUN/rows.jsonl ] && { echo "not started: $RUN has rows"; exit 1; }
while :; do
  if [ $WIDE = 1 ]; then C=$ALL; LANES=60; MIN=30; else C=$CPUS; LANES=12; MIN=6; fi
  $P -B src/runner.py run --plan src/release/plan_v12fv_fresh.json --out $RUN --lanes $LANES --min-lanes $MIN --busy-limit 1.01 --allowed-cpus $C >> $RUN.log 2>&1 &
  PID=$!; SWITCH=0; LOW=0
  echo "runner $PID started $RUN on $LANES lanes $(date -u +%H:%M:%S)"
  while kill -0 $PID 2>/dev/null; do
    sleep 150
    kill -0 $PID 2>/dev/null || break
    LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
    N=$(echo "$LINE" | sed -n 's/.*last 10 min: \([0-9]*\) speed.*/\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \([0-9]*\) expansions.*/\1/p')
    if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
    echo "$(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
    if [ "$LOW" -ge 4 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; wait $PID 2>/dev/null; echo "ended $RUN early"; exit 1; fi
    if [ $WIDE = 0 ] && quiet $2 $3; then SWITCH=1; WIDE=1; echo "other run over: widening $(date -u +%H:%M:%S)"; kill -TERM $PID; break; fi
  done
  wait $PID 2>/dev/null
  if [ $SWITCH = 1 ]; then continue; fi
  N=$(wc -l < $RUN/rows.jsonl 2>/dev/null || echo 0)
  [ "$N" -ge 400 ] && break
  TRY=$((TRY+1)); [ $TRY -ge 4 ] && { echo "stopped for review: $RUN at $N rows"; exit 1; }
  echo "runner gone at $N rows; on the 12 lanes again"; WIDE=0; sleep 60
done
echo "all done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
