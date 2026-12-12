#!/bin/bash
# Sketch5, after the recognition trial has ended (its lanes, cores 88-127 with siblings 216-255, are free):
#   1. rc9's mark on the top-twelve replay cases (criterion 3 of TOP5_GOAL.md), cores 88-107 and siblings;
#   2. the offline king measure: v11's belief on the gate's held-out arena game sides with CHECK_KING=1,
#      ten parts on cores 108-127 and siblings (as runs/policy-net/sharp/sharp.sh did on other cores).
# Start it detached:  (setsid nohup bash src/stage-top5-baselines.sh > runs/stage-top5-baselines.log 2>&1 < /dev/null &)
# It refuses to start while the trial's runner is alive, so that nothing of ours shares a core with a game.
cd /mnt/md0/jcliu/fow-arena-route
PY=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
SF=/mnt/md0/jcliu/fow-arena-route/sf-fast-sse2/src/stockfish
count() { if [ -f "$1" ]; then wc -l < "$1"; else echo 0; fi; }

if pgrep -f "runner.py run --plan src/release/plan_v12lines15_switch.json" > /dev/null; then
  echo "the trial's runner is still alive: not started"; exit 1
fi
[ "$(count runs/v12lines15-switch/rows.jsonl)" -ge 160 ] || { echo "the trial has $(count runs/v12lines15-switch/rows.jsonl) of 160 rows: not started"; exit 1; }

# 2 first (short): compile on two of its own cores, then ten parts.
K=runs/king-share
mkdir -p $K
if [ ! -x $K/belief_check_king ]; then
  taskset -c 108-109 c++ -O3 -std=c++17 -pthread -I v7-fast69/native src/move_policy/belief_check_king.cpp -o $K/belief_check_king > $K/compile.log 2>&1 \
    || { echo "compile failed, see $K/compile.log"; }
fi
if [ -x $K/belief_check_king ]; then
  (
    pids=()
    for c in 0 1 2 3 4 5 6 7 8 9; do
      a=$((108 + 2 * c)); b=$((a + 1)); s=$((a + 128)); t=$((b + 128))
      env CHECK_KING=1 CHECK_SHARP=1 CHECK_CAPACITY=1000000 CHECK_BOOK=runs/policy-v1/book-train.book CHECK_ENGINE=$SF CHECK_ENGINE_TOP=2000 \
          CHECK_ENGINE_SECONDS=1000000 CHECK_ENGINE_THREADS=3 CHECK_ENGINE_TERMS=2.816,-7.948,0.032,0.358 \
          taskset -c $a,$b,$s,$t $K/belief_check_king runs/policy-v1/table-all.bin 100000 0.1 \
          < runs/policy-net/gate/part-$c.txt > $K/E-$c.txt 2> $K/E-$c.err &
      pids+=($!)
    done
    wait "${pids[@]}"
    cat $K/E-?.txt > $K/E.txt
    taskset -c 108-109 $PY -B src/analysis/king_share_report.py $K/E.txt > $K/report.txt 2>&1
    echo done > $K/done
  ) &
fi

# 1: replay rc9 (release/v12-def: the same engine and settings) on the cases until every case has a row.
total=$(zcat runs/top12-replay/cases.jsonl.gz | wc -l)
for attempt in $(seq 1 200); do
  [ "$(count runs/top12-replay/rc9/rows.jsonl)" -ge "$total" ] && break
  $PY -B src/replay.py run --cases runs/top12-replay/cases.jsonl.gz --sets top12 --package release/v12-def --out runs/top12-replay/rc9 \
      --lanes 10 --min-lanes 3 --busy-limit 1.01 --allowed-cpus 88-107,216-235 >> runs/top12-replay/rc9.log 2>&1
  sleep 40
done
$PY -B src/walkin_report.py runs/top12-replay rc9 > runs/top12-replay/report-rc9.txt 2>&1
echo done > runs/top12-replay/rc9.done
wait
echo ALL-DONE
