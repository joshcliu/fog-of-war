#!/bin/bash
# Build worker fast90 on Sketch5 (pinned to the cores given as $1): fast89 (fast87's fog shelter plus the corrected
# king-step floor) plus the runner terms (fast_eval/run_install.py: FOW_LEAF_RUN, FOW_LEAF_RUN_THEIRS). Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast90 ] && { echo "v7-fast90 exists"; exit 1; }
[ -e src/fast_eval90 ] && { echo "src/fast_eval90 exists"; exit 1; }
cp -r src/fast_eval89 src/fast_eval90
cp src/run_install.py.v1 src/fast_eval90/run_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval90/prepare.py $R v7-fast90 sf-fast-sse2 > v7-fast90.prepare.log 2>&1
cd v7-fast90
$P ../src/fast_eval90/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate shelter king_step run; do $P ../src/fast_eval90/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
