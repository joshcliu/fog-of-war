#!/bin/bash
# Sketch5: rc9's marks on the two older replay sets named in criterion 3 of TOP5_GOAL.md, cores 88-107 and siblings:
#   1. the walk-in set (runs/walkin/cases.jsonl.gz, 120 cases), report by src/walkin_report.py;
#   2. the king-attack set (src/silent-check-cases-v1.jsonl.gz, 89 fogitos + first 200 field = 289), summary by replay.py.
# rc9 is release/v12-def here: the same engine and settings (the opening lines do not act at these plies).
# Start it detached:  (setsid nohup bash src/stage-rc9-old-sets.sh > runs/stage-rc9-old-sets.log 2>&1 < /dev/null &)
cd /mnt/md0/jcliu/fow-arena-route
PY=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
count() { if [ -f "$1" ]; then wc -l < "$1"; else echo 0; fi; }
for attempt in $(seq 1 200); do
  [ "$(count runs/walkin/rc9/rows.jsonl)" -ge 120 ] && break
  $PY -B src/replay.py run --cases runs/walkin/cases.jsonl.gz --sets walkin --package release/v12-def --out runs/walkin/rc9 \
      --lanes 10 --min-lanes 3 --busy-limit 1.01 --allowed-cpus 88-107,216-235 >> runs/walkin/rc9.log 2>&1
  sleep 40
done
$PY -B src/walkin_report.py runs/walkin rc9 > runs/walkin/report-rc9.txt 2>&1
echo done > runs/walkin/rc9.done
for attempt in $(seq 1 200); do
  [ "$(count runs/replay2-v12-rc9/rows.jsonl)" -ge 289 ] && break
  $PY -B src/replay.py run --cases src/silent-check-cases-v1.jsonl.gz --sets fogitos,field --limit 200 --package release/v12-def --out runs/replay2-v12-rc9 \
      --lanes 10 --min-lanes 3 --busy-limit 1.01 --allowed-cpus 88-107,216-235 >> runs/replay2-v12-rc9.log 2>&1
  sleep 40
done
$PY -B src/replay.py summarize --out runs/replay2-v12-rc9 > runs/replay2-v12-rc9.summary.txt 2>&1
echo done > runs/replay2-v12-rc9.done
echo ALL-DONE
