#!/bin/bash
# Sketch5: the final combination against the live build, second form (same plans). Waits for the smoke's runner (process
# id $1) and for the other agent's runner to drain (process id $2, stopped at the owner's word), checks the smoke, then
# plays the combined build's 200 games first and the two parts' 400 after, on up to 62 lanes.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
ALL=0-79,84-127,128-207,212-255
RUN=runs/final
while [ -e /proc/$1 ]; do sleep 5; done
OK=$($P - <<'PY'
import collections, glob, json
rows = [json.loads(x) for x in open('runs/final-smoke/rows.jsonl')]
bad = [r for r in rows if r.get('failedSide') or r.get('infra')]
seen = collections.defaultdict(lambda: dict(turns=0, cold=0, reused=0, fog=0))
for f in glob.glob('runs/final-smoke/metrics/*.candidate.jsonl'):
    s = seen[f.split('/')[-1].split('-')[0]]
    for line in open(f):
        try: d = json.loads(line)
        except ValueError: continue
        s['turns'] += 1; s['cold'] += d.get('posteriorMode') == 'cold'; s['reused'] += d.get('posteriorReused') or 0; s['fog'] = max(s['fog'], d.get('fogLeaves') or 0)
g = lambda a, k: seen[a][k]
good = len(rows) == 6 and not bad and min(r['candidateClock'] for r in rows) > 15 and g('BOTH', 'cold') > 0 and g('KLC', 'cold') > 0 and g('FVP', 'cold') == 0 \
    and g('BOTH', 'reused') == 0 and g('KLC', 'reused') == 0 and g('BOTH', 'fog') > 0 and g('FVP', 'fog') > 0 and g('KLC', 'fog') == 0
print('ok' if good else 'bad', len(rows), len(bad), {k: dict(v) for k, v in seen.items()}, 'lowest clock %.0f' % min(r['candidateClock'] for r in rows))
PY
)
echo "smoke $(date -u +%H:%M:%S) check: $OK"
case "$OK" in ok*) ;; *) echo "smoke not clean: stopped for review"; exit 1;; esac
while [ -e /proc/$2 ]; do sleep 5; done
echo "lanes free $(date -u +%H:%M:%S)"
stage() {   # arms, rows wanted
  TRY=0
  while :; do
    $P -B src/runner.py run --plan src/release/plan_final.json --out $RUN --arms $1 --lanes 62 --min-lanes 12 --busy-limit 1.01 --allowed-cpus $ALL >> $RUN.log 2>&1 &
    PID=$!; LOW=0
    echo "runner $PID started $RUN arms $1 $(date -u +%H:%M:%S)"
    sleep 20; tail -n 1 $RUN.log | $P -c "import sys,json; d=json.loads(sys.stdin.read()); print('lanes', len(d['lanes']))" 2>/dev/null
    while kill -0 $PID 2>/dev/null; do
      sleep 100
      kill -0 $PID 2>/dev/null || break
      LINE=$(nice -n 19 python3 src/undo_watch.py $RUN 2>/dev/null | tail -n 1)
      N=$(echo "$LINE" | sed -n 's/.*last 10 min: \([0-9]*\) speed.*/\1/p'); V=$(echo "$LINE" | sed -n 's/.*speed \([0-9]*\) expansions.*/\1/p')
      if [ -n "$N" ] && [ -n "$V" ] && [ "$N" -ge 20 ] && [ "$V" -lt 1100 ]; then LOW=$((LOW+1)); else LOW=0; fi
      echo "$(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl 2>/dev/null) started-in-10-min $N speed $V low-in-a-row $LOW"
      if [ "$LOW" -ge 6 ]; then echo "speed rule: stopping runner $PID"; kill -TERM $PID; wait $PID 2>/dev/null; echo "ended $RUN early"; exit 1; fi
    done
    wait $PID 2>/dev/null
    N=$(wc -l < $RUN/rows.jsonl 2>/dev/null || echo 0)
    [ "${N:-0}" -ge $2 ] && break
    TRY=$((TRY+1)); [ $TRY -ge 4 ] && { echo "stopped for review: $RUN at $N rows"; exit 1; }
    sleep 30
  done
}
stage BOTH 200
echo "combined build done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
stage BOTH,KLC,FVP 600
echo "all done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
