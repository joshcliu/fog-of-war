#!/bin/bash
# Sketch5: the three legs of the v12-rc14 check, one after another on 62 lanes, each with the speed rule:
# the opponent's speed over games started in the last ten minutes (at least 20 of them) under 1,100 expansions
# per search second twice in a row stops the leg. The next leg starts only if the one before ended complete
# with no failure.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
leg() {   # leg RUNNER PLAN RUN GAMES
  RUNNER=$1; PLAN=$2; RUN=$3; GAMES=$4
  if [ -e $RUN ]; then echo "not started: $RUN exists"; return 1; fi
  $P -B src/$RUNNER run --plan src/release/$PLAN --out $RUN \
     --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus 0-79,84-127,128-207,212-255 > $RUN.log 2>&1 &
  PID=$!
  echo "$RUN: runner $PID started $(date -u +%H:%M:%S)"
  LOW=0
  while kill -0 $PID 2>/dev/null; do
    sleep 300
    kill -0 $PID 2>/dev/null || break
    LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
    N=$(echo "$LINE" | sed -n 's/.*last 10 min: \([0-9]*\) speed.*/\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \([0-9]*\) expansions.*/\1/p')
    if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
    echo "$(date -u +%H:%M:%S) $RUN rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
    if [ "$LOW" -ge 2 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; break; fi
  done
  wait $PID 2>/dev/null
  ROWS=$(wc -l < $RUN/rows.jsonl 2>/dev/null); ROWS=${ROWS:-0}
  BAD=$(python3 -c "
import json,sys
print(sum(1 for l in open(sys.argv[1]) if (lambda r: r.get('failedSide') or r.get('infra'))(json.loads(l))))" $RUN/rows.jsonl 2>/dev/null); BAD=${BAD:-1}
  echo "$RUN: ended $(date -u +%H:%M:%S) rows $ROWS of $GAMES, rows with a failure $BAD"
  [ "$ROWS" -ge "$GAMES" ] && [ "$BAD" -eq 0 ]
}
leg runner_spar.py plan_v12rc14_spar.json runs/v12rc14-spar 600 || { echo "queue stopped after the first leg"; exit 1; }
leg runner.py plan_v12rc14_def.json runs/v12rc14-def 600 || { echo "queue stopped after the second leg"; exit 1; }
leg runner.py plan_v12rc14_v11.json runs/v12rc14-v11 400 || { echo "queue stopped after the third leg"; exit 1; }
echo "queue complete $(date -u +%H:%M:%S)"
