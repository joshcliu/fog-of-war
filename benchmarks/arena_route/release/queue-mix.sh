#!/bin/bash
# Sketch5: rc15 with the search's opponent taking part of its play from the fitted move model (FOW_MODEL_MIX).
# Waits for the other agent's run (two process ids given as arguments), then for a quiet host, then plays a smoke of
# four games and the two registered legs, with the day's speed rule.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
CPUS=0-79,84-127,128-207,212-255
for W in "$@"; do while [ -e /proc/$W ]; do sleep 30; done; done
echo "waited-for runs gone $(date -u +%H:%M:%S)"
Q=0
while [ $Q -lt 3 ]; do
  sleep 60
  L=$(cut -d' ' -f1 /proc/loadavg | cut -d. -f1)
  if [ "$L" -lt 30 ]; then Q=$((Q+1)); else Q=0; fi
done
echo "host quiet $(date -u +%H:%M:%S) load $(cat /proc/loadavg)"
[ -e runs/v12mix-smoke ] && { echo "not started: smoke exists"; exit 1; }
$P -B src/runner.py run --plan src/release/plan_v12mix_smoke.json --out runs/v12mix-smoke --lanes 4 --min-lanes 2 --busy-limit 1.01 --allowed-cpus $CPUS > runs/v12mix-smoke.log 2>&1
N=$(wc -l < runs/v12mix-smoke/rows.jsonl 2>/dev/null)
OK=$($P - <<'PY'
import glob, gzip, json
rows = [json.loads(x) for x in open('runs/v12mix-smoke/rows.jsonl')]
bad = [r for r in rows if r.get('failedSide') or r.get('infra')]
nodes = 0
for f in glob.glob('runs/v12mix-smoke/metrics/*'):
    op = gzip.open if f.endswith('.gz') else open
    with op(f, 'rt', errors='replace') as h:
        for line in h:
            i = line.find('"modelNodes"')
            if i >= 0:
                try: nodes = max(nodes, float(line[i + 13:i + 33].split(',')[0].split('}')[0].strip(': ')))
                except ValueError: pass
print('ok' if len(rows) == 4 and not bad and nodes > 0 else 'bad', len(rows), len(bad), nodes)
PY
)
echo "smoke rows $N check: $OK"
case "$OK" in ok*) ;; *) echo "smoke not clean: stopped for review"; exit 1;; esac
leg() {
  RUN=runs/v12mix-$1; RUNNER=$2
  [ -e $RUN ] && { echo "not started: $RUN exists"; return; }
  $P -B src/$RUNNER run --plan src/release/plan_v12mix_$1.json --out $RUN --lanes 62 --min-lanes 31 --busy-limit 1.01 --allowed-cpus $CPUS > $RUN.log 2>&1 &
  PID=$!
  echo "runner $PID started $RUN $(date -u +%H:%M:%S)"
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
  echo "ended $RUN $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
}
leg def runner.py
leg spar runner_spar.py
echo "all done $(date -u +%H:%M:%S)"
