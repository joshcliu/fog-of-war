#!/bin/bash
# Build worker fast85 on Sketch5 (pinned to the cores given as $1): fast84 with the root recipe switchable after the
# opening (fast_eval/recipe_gate_install.py: FOW_RECIPE_AFTER, FOW_RECIPE_EARLY_TOP) and the see term switchable late
# (fast_eval/see_gate_install.py: FOW_LEAF_SEE_AFTER). Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast85 ] && { echo "v7-fast85 exists"; exit 1; }
[ -d src/fast_eval85 ] || { cp -r src/fast_eval84 src/fast_eval85; }
cp src/recipe_gate_install.py.new src/fast_eval85/recipe_gate_install.py
cp src/see_gate_install.py.new src/fast_eval85/see_gate_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval85/prepare.py $R v7-fast85 sf-fast-sse2 > v7-fast85.prepare.log 2>&1
cd v7-fast85
$P ../src/fast_eval85/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate; do $P ../src/fast_eval85/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
