#!/bin/bash
# Sketch5: the recipe-parts screen against the board-told opponent (plan_v12_recipe_parts_spar.json), with the
# day's speed rule applied here so that it holds when nobody is polling: the opponent's speed over games started
# in the last ten minutes (at least 20 of them) under 1,100 expansions per search second twice in a row stops the runner.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
RUN=runs/v12-recipe-parts-spar
if [ -e $RUN ]; then echo "not started: $RUN exists"; exit 1; fi
$P -B src/runner_spar.py run --plan src/release/plan_v12_recipe_parts_spar.json --out $RUN \
   --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus 0-79,84-127,128-207,212-255 > $RUN.log 2>&1 &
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
