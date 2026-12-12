#!/bin/bash
# Sketch5: rc15 with the search's opponent taking part of its play from the fitted move model (FOW_MODEL_MIX).
# Third form of queue-mix.sh (same plans; the smoke was clean at 21:00 UTC; readers are pinned to cores 124-127
# and their siblings, outside every lane here, because the runner takes a pinned process for a busy lane): starts at
# once on the 12 lanes that the head-to-head (process id in $1)
# does not use; when that run has ended and the host is quiet, stops its own runner and resumes it on 60.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=100-123,228-251
ALL=0-79,84-123,128-207,212-251
H2H=$1
quiet() { L=$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1); [ ! -e /proc/$H2H ] && [ "$L" -lt 75 ]; }
leg() {
  RUN=runs/v12mix-$1; RUNNER=$2; WIDE=0
  [ -e $RUN/rows.jsonl ] && { echo "not started: $RUN has rows"; return; }
  if quiet; then WIDE=1; fi
  while :; do
    if [ $WIDE = 1 ]; then C=$ALL; LANES=60; MIN=30; else C=$CPUS; LANES=12; MIN=6; fi
    $P -B src/$RUNNER run --plan src/release/plan_v12mix_$1.json --out $RUN --lanes $LANES --min-lanes $MIN --busy-limit 1.01 --allowed-cpus $C >> $RUN.log 2>&1 &
    PID=$!; SWITCH=0; LOW=0
    echo "runner $PID started $RUN on $LANES lanes $(date -u +%H:%M:%S)"
    while kill -0 $PID 2>/dev/null; do
      sleep 300
      kill -0 $PID 2>/dev/null || break
      LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
      N=$(echo "$LINE" | sed -n 's/.*last 10 min: \([0-9]*\) speed.*/\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \([0-9]*\) expansions.*/\1/p')
      if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
      echo "$(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
      if [ "$LOW" -ge 2 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; wait $PID 2>/dev/null; echo "ended $RUN early"; return; fi
      if [ $WIDE = 0 ] && quiet; then SWITCH=1; WIDE=1; echo "head-to-head over: widening $(date -u +%H:%M:%S)"; kill -TERM $PID; break; fi
    done
    wait $PID 2>/dev/null
    [ $SWITCH = 1 ] || break
  done
  [ -s $RUN/rows.jsonl ] || { echo "stopped for review: $RUN played nothing"; exit 1; }
  echo "ended $RUN $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
}
leg def runner.py
leg spar runner_spar.py
echo "all done $(date -u +%H:%M:%S)"
