#!/bin/bash
# Build worker fast89 on Sketch5 (pinned to the cores given as $1): fast87 (fast85 with the fog-shelter term) plus the
# corrected king-step floor (fast_eval/king_step_install.py: FOW_KING_STEP; replaces only on a floor difference of the
# gap or more). fast88 carried the first, defective form of the rule. Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast89 ] && { echo "v7-fast89 exists"; exit 1; }
[ -e src/fast_eval89 ] && { echo "src/fast_eval89 exists"; exit 1; }
cp -r src/fast_eval87 src/fast_eval89
cp src/king_step_install.py.v2 src/fast_eval89/king_step_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval89/prepare.py $R v7-fast89 sf-fast-sse2 > v7-fast89.prepare.log 2>&1
cd v7-fast89
$P ../src/fast_eval89/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate shelter king_step; do $P ../src/fast_eval89/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
