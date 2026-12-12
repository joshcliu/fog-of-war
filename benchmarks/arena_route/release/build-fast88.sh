#!/bin/bash
# Build worker fast88 on Sketch5 (pinned to the cores given as $1): fast87 (fast85 with the fog-shelter term,
# fast_eval/shelter_install.py) plus the king-step floor under the king check (fast_eval/king_step_install.py:
# FOW_KING_STEP). The lift-window what-if of fast86 is not part of this line. Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast88 ] && { echo "v7-fast88 exists"; exit 1; }
[ -e src/fast_eval88 ] && { echo "src/fast_eval88 exists"; exit 1; }
cp -r src/fast_eval87 src/fast_eval88
cp src/king_step_install.py.new src/fast_eval88/king_step_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval88/prepare.py $R v7-fast88 sf-fast-sse2 > v7-fast88.prepare.log 2>&1
cd v7-fast88
$P ../src/fast_eval88/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate shelter king_step; do $P ../src/fast_eval88/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
