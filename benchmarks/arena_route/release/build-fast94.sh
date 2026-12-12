#!/bin/bash
# Build worker fast94 on Sketch5 (pinned to the cores given as $1): fast93 with mirror boards valued by the learned form
# (fast_eval/mirror_fog_install.py). Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast94 ] && { echo "v7-fast94 exists"; exit 1; }
[ -e src/fast_eval94 ] && { echo "src/fast_eval94 exists"; exit 1; }
cp -r src/fast_eval93 src/fast_eval94
cp src/mirror_fog_install.py.v1 src/fast_eval94/mirror_fog_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval94/prepare.py $R v7-fast94 sf-fast-sse2 > v7-fast94.prepare.log 2>&1
cd v7-fast94
$P ../src/fast_eval94/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate shelter king_step run slip fogvalue model_raw mirror_fog; do $P ../src/fast_eval94/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
