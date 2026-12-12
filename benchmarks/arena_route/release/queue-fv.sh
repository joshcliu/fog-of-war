#!/bin/bash
# Sketch5: leaf values learned from fog games (FOW_FOG_VALUE, worker fast92) against rc15's. Packs the test build, plays a
# smoke (eight games), then both legs on 48 lanes, beside the model-mix study on cores 100-123.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-99,128-207,212-227
$P -B src/runner.py run --plan src/release/plan_v12fv_smoke.json --out runs/v12fv-smoke --lanes 8 --min-lanes 4 --busy-limit 1.01 --allowed-cpus $CPUS > runs/v12fv-smoke.log 2>&1
OK=$($P - <<'PY'
import glob, json
rows = [json.loads(x) for x in open('runs/v12fv-smoke/rows.jsonl')]
bad = [r for r in rows if r.get('failedSide') or r.get('infra')]
leaves = {}
for f in glob.glob('runs/v12fv-smoke/metrics/*.candidate.jsonl'):
    arm = f.split('/')[-1].split('-')[0]
    for line in open(f):
        try: leaves[arm] = max(leaves.get(arm, 0), json.loads(line).get('fogLeaves') or 0)
        except ValueError: pass
good = len(rows) == 8 and not bad and leaves.get('RC15', 0) == 0 and all(leaves.get(a, 0) > 0 for a in ('FV', 'FVH', 'FVP')) and min(r['candidateClock'] for r in rows) > 15
print('ok' if good else 'bad', len(rows), len(bad), leaves, 'lowest clock %.0f' % min(r['candidateClock'] for r in rows))
PY
)
echo "smoke $(date -u +%H:%M:%S) check: $OK"
case "$OK" in ok*) ;; *) echo "smoke not clean: stopped for review"; exit 1;; esac
leg() {
  RUN=runs/v12fv-$1; RUNNER=$2
  [ -e $RUN/rows.jsonl ] && { echo "not started: $RUN has rows"; return; }
  $P -B src/$RUNNER run --plan src/release/plan_v12fv_$1.json --out $RUN --lanes 48 --min-lanes 40 --busy-limit 1.01 --allowed-cpus $CPUS >> $RUN.log 2>&1 &
  PID=$!; LOW=0
  echo "runner $PID started $RUN $(date -u +%H:%M:%S)"
  while kill -0 $PID 2>/dev/null; do
    sleep 300
    kill -0 $PID 2>/dev/null || break
    LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
    N=$(echo "$LINE" | sed -n 's/.*last 10 min: \([0-9]*\) speed.*/\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \([0-9]*\) expansions.*/\1/p')
    if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
    echo "$(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
    if [ "$LOW" -ge 2 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; wait $PID 2>/dev/null; echo "ended $RUN early"; return; fi
  done
  wait $PID 2>/dev/null
  [ -s $RUN/rows.jsonl ] || { echo "stopped for review: $RUN played nothing"; exit 1; }
  echo "ended $RUN $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
}
leg def runner.py
leg spar runner_spar.py
echo "all done $(date -u +%H:%M:%S)"
