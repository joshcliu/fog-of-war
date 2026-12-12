#!/bin/bash
# Sketch5: the final combination (learned leaf values, fresh roots with priced root choice, both) against the live build.
# Waits for my own stopped runner (process id $1) to drain, plays a six-game smoke, then 600 games: on 12 lanes while the
# other agent's run (process ids $2 and $3) goes on, on 60 after.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=100-123,228-251
ALL=0-79,84-123,128-207,212-251
RUN=runs/final
while [ -e /proc/$1 ]; do sleep 10; done
echo "drained $(date -u +%H:%M:%S), rows $(wc -l < runs/v12fv-fresh/rows.jsonl)"
$P -B src/runner.py run --plan src/release/plan_final_smoke.json --out runs/final-smoke --lanes 6 --min-lanes 3 --busy-limit 1.01 --allowed-cpus $CPUS > runs/final-smoke.log 2>&1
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
others() { [ -e /proc/$1 ] || [ -e /proc/$2 ] || pgrep -u jcliu -f "runner.*run --plan" -a | grep -v final | grep -q .; }
quiet() { L=$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1); ! others $1 $2 && [ "$L" -lt 85 ]; }
WIDE=0; TRY=0
[ -e $RUN/rows.jsonl ] && { echo "not started: $RUN has rows"; exit 1; }
while :; do
  if [ $WIDE = 1 ]; then C=$ALL; LANES=60; MIN=30; else C=$CPUS; LANES=12; MIN=6; fi
  $P -B src/runner.py run --plan src/release/plan_final.json --out $RUN --lanes $LANES --min-lanes $MIN --busy-limit 1.01 --allowed-cpus $C >> $RUN.log 2>&1 &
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
  [ "$N" -ge 600 ] && break
  TRY=$((TRY+1)); [ $TRY -ge 4 ] && { echo "stopped for review: $RUN at $N rows"; exit 1; }
  echo "runner gone at $N rows; on the 12 lanes again"; WIDE=0; sleep 60
done
echo "all done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
