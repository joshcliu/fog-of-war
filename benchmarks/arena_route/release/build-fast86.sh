#!/bin/bash
# Build worker fast86 on Sketch5 (pinned to the cores given as $1): fast85 with the truth-lift what-if limited to a
# window of our moves (fast_eval/lift_gate_install.py: FOW_TRUTH_LIFT_AFTER, FOW_TRUTH_LIFT_UNTIL). A what-if worker,
# never for a release. Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast86 ] && { echo "v7-fast86 exists"; exit 1; }
[ -d src/fast_eval86 ] || { cp -r src/fast_eval85 src/fast_eval86; }
cp src/lift_gate_install.py.new src/fast_eval86/lift_gate_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval86/prepare.py $R v7-fast86 sf-fast-sse2 > v7-fast86.prepare.log 2>&1
cd v7-fast86
$P ../src/fast_eval86/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate lift_gate; do $P ../src/fast_eval86/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
