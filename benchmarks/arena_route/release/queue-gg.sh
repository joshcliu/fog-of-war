#!/bin/bash
# Sketch5: the parts of Greek Gift's bot that rc18 lacks, screened on it (plan release/plan_gg.json), then the best, if it reads 53% or more, on 200
# fresh pairs (release/plan_gg2_ARM.json).
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
ALL=0-79,84-127,128-207,212-255
check() {   # runs beside the first games
  for i in $(seq 1 120); do sleep 15; [ "$(wc -l < $RUN/rows.jsonl 2>/dev/null || echo 0)" -ge 12 ] && break; done
  nice -n 19 $P -B - <<PY
import json,glob,sys
rows=[json.loads(l) for l in open("$RUN/rows.jsonl")]
bad=[r for r in rows if r["failedSide"] or r["infra"]]
t=dict(turns=0,cold=0,fog=0)
for f in glob.glob("$RUN/metrics/*.candidate.jsonl"):
    for l in open(f):
        try: d=json.loads(l)
        except ValueError: continue
        if not d.get("expansions"): continue
        t["turns"]+=1;t["cold"]+=d.get("posteriorMode")=="cold";t["fog"]+=(d.get("fogLeaves") or 0)>0
ok=not bad and t["turns"]>0 and min(t["cold"],t["fog"])>0.95*t["turns"]
print("first games check:","ok" if ok else "NOT OK",len(rows),"rows, failures",len(bad),t)
sys.exit(0 if ok else 1)
PY
  if [ $? -ne 0 ]; then echo "stopped for review: first games check"; touch $RUN.review; kill -TERM $(cat $RUN.pid); fi
}
stage() {   # arms, rows wanted
  TRY=0
  while :; do
    $P -B src/runner.py run --plan src/release/$PLAN --out $RUN --arms $1 --lanes 62 --min-lanes 12 --busy-limit 1.01 --allowed-cpus $ALL >> $RUN.log 2>&1 &
    PID=$!; LOW=0; echo $PID > $RUN.pid; [ $TRY -eq 0 ] && check &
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
    [ -e $RUN.review ] && { echo "stopped for review"; exit 1; }
    N=$(wc -l < $RUN/rows.jsonl 2>/dev/null || echo 0)
    [ "${N:-0}" -ge $2 ] && break
    TRY=$((TRY+1)); [ $TRY -ge 4 ] && { echo "stopped for review: $RUN at $N rows"; exit 1; }
    sleep 30
  done
}
PLAN=plan_gg.json; RUN=runs/ggall
stage MIR,CLK,U,GGALL 800
echo "screen done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
BEST=$($P -B - <<'PY'
import json,collections
d=collections.defaultdict(list); low={}
for l in open("runs/ggall/rows.jsonl"):
    r=json.loads(l); d[r["arm"]].append(r["points"]); low[r["arm"]]=min(low.get(r["arm"],999),r["candidateClock"])
s={a:sum(v)/len(v) for a,v in d.items()}
a=max(("MIR","CLK","U","GGALL"),key=lambda k:s[k] if low[k]>=10 else 0)
print(a if s[a]>=.53 and low[a]>=10 else "none")
PY
)
echo "best $BEST"
if [ "$BEST" = none ]; then echo "all done: no arm at 53%"; exit 0; fi
PLAN=plan_gg2_$BEST.json; RUN=runs/ggall2
stage $BEST 400
echo "all done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
