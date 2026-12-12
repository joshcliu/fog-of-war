#!/bin/bash
# Sketch5: rc10, rc17, rc18 and rc19 against the board-told opponent (release/plan_cross_told.json), then rc10 and rc19
# against the plain v12-def (release/plan_cross_def.json) on the seeds of runs/rc18-spar.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
ALL=0-79,84-127,128-207,212-255
check() {   # runs beside the first games
  for i in $(seq 1 120); do sleep 15; [ "$(wc -l < $RUN/rows.jsonl 2>/dev/null || echo 0)" -ge 12 ] && break; done
  nice -n 19 $P -B - <<PY
import json,glob,sys
rows=[json.loads(l) for l in open("$RUN/rows.jsonl")]
bad=[r for r in rows if r["failedSide"] or r["infra"]]
turns=told=0
for f in glob.glob("$RUN/metrics/*.opponent.jsonl"):
    for l in open(f):
        try: d=json.loads(l)
        except ValueError: continue
        if not d.get("expansions"): continue
        turns+=1;told+=bool(d.get("truthLifted"))
want="told" in "$RUN"
ok=not bad and turns>0 and (told>0.5*turns if want else told==0)
print("first games check:","ok" if ok else "NOT OK",len(rows),"rows, failures",len(bad),"opponent turns",turns,"told",told)
sys.exit(0 if ok else 1)
PY
  if [ $? -ne 0 ]; then echo "stopped for review: first games check"; touch $RUN.review; kill -TERM $(cat $RUN.pid); fi
}
stage() {   # arms, rows wanted
  TRY=0
  while :; do
    $P -B src/runner_spar.py run --plan src/release/$PLAN --out $RUN --arms $1 --lanes 62 --min-lanes 12 --busy-limit 1.01 --allowed-cpus $ALL >> $RUN.log 2>&1 &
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
PLAN=plan_cross_told.json; RUN=runs/cross-told
stage RC10,RC17,RC18,RC19 480
echo "first leg done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
PLAN=plan_cross_def.json; RUN=runs/cross-def
stage RC10,RC19 300
echo "all done $(date -u +%H:%M:%S) rows $(wc -l < $RUN/rows.jsonl)"
