#!/bin/bash
# Sketch5: when the earlier-builds queue (PID given) has ended, start the hide screen on 44 lanes and the
# final-move screen's registered opponent-seat replay on the other 18.
cd /mnt/md0/jcliu/fow-arena-route
P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
while kill -0 "$1" 2>/dev/null; do sleep 30; done
echo "queue ended $(date -u +%H:%M:%S)"
( setsid nohup bash src/opp-seat.sh runs/v12-final-def 80 92-127,220-255 R11 S20 > runs/opp-seat-final.log 2>&1 < /dev/null & )
$P -B src/runner.py run --plan src/release/plan_v12_hide_def.json --out runs/v12-hide-def --lanes 44 --min-lanes 22 --busy-limit 1.01 \
   --allowed-cpus 0-79,84-91,128-207,212-219 > runs/v12-hide-def.log 2>&1
echo "hide screen ended $(date -u +%H:%M:%S)"
