#!/bin/bash
# Sketch5: package the candidates (rc15 rc16) on worker fast91, check each zip, play a smoke, then the three
# confirmation legs (submitted v9, the twin, the board-told opponent), one after another on 62 lanes with the
# day's speed rule. Each step runs only if the one before was clean. Started by hand when no scored game plays.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-127,128-207,212-255
for N in rc15 rc16; do
  if [ ! -e release/v12-$N.zip ]; then
    $P -B src/release/package.py /mnt/md0/jcliu/fow-arena-route v12-$N v7-fast91 sf-fast-sse2 3 src/release/settings_v12_$N.json 2>&1 | tail -n 3
  fi
  [ -e release/v12-$N.zip ] || { echo "v12-$N not packaged: stopping"; exit 1; }
  ZIPCHECK_CPUS=124,252,125,253 $P -B src/zip_check_cpus.py release/v12-$N.zip > runs/zipcheck-v12-$N.log 2>&1
  echo "$(date -u +%H:%M:%S) v12-$N zip check exit $? : $(tail -n 1 runs/zipcheck-v12-$N.log | cut -c1-200)"
  sha256sum release/v12-$N.zip
done
SMOKE=runs/v12fog-confirm-smoke
if [ -e $SMOKE ]; then echo "not started: $SMOKE exists"; exit 1; fi
$P -B src/runner.py run --plan src/release/plan_v12fog_confirm_smoke.json --out $SMOKE --lanes 12 --min-lanes 4 --busy-limit 1.01 --allowed-cpus $CPUS > $SMOKE.log 2>&1
LINE=$(python3 src/undo_watch.py $SMOKE 2>/dev/null | grep "rows ")
echo "$(date -u +%H:%M:%S) smoke: $LINE"
python3 -B src/fog_metric.py $SMOKE 2>&1 | cut -c1-330
ROWS=$(wc -l < $SMOKE/rows.jsonl 2>/dev/null || echo 0)
if [ "$ROWS" -ne 12 ] || ! echo "$LINE" | grep -q "failures {}"; then echo "smoke not clean (rows $ROWS): stopping for review"; exit 1; fi
leg() {   # leg RUNNER PLAN RUN GAMES
  RUNNER=$1; PLAN=$2; RUN=$3; GAMES=$4
  if [ -e $RUN ]; then echo "not started: $RUN exists"; return 1; fi
  $P -B src/$RUNNER run --plan src/release/$PLAN --out $RUN \
     --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus $CPUS > $RUN.log 2>&1 &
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
leg runner.py plan_v12fog_confirm_v9.json runs/v12fog-confirm-v9 300 || { echo "queue stopped after the first leg"; exit 1; }
leg runner.py plan_v12fog_confirm_def.json runs/v12fog-confirm-def 300 || { echo "queue stopped after the second leg"; exit 1; }
leg runner_spar.py plan_v12fog_confirm_spar.json runs/v12fog-confirm-spar 300 || { echo "queue stopped after the third leg"; exit 1; }
echo "queue complete $(date -u +%H:%M:%S)"
