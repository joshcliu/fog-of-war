#!/bin/bash
# Build worker fast92 on Sketch5 (pinned to the cores given as $1): fast91 plus leaf values learned from the results of
# fog games (fast_eval/fogvalue_install.py: FOW_FOG_VALUE, FOW_FOG_FORM). Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast92 ] && { echo "v7-fast92 exists"; exit 1; }
[ -e src/fast_eval92 ] && { echo "src/fast_eval92 exists"; exit 1; }
cp -r src/fast_eval91 src/fast_eval92
cp src/fogvalue_install.py.v1 src/fast_eval92/fogvalue_install.py
cp fog_value/weights.json src/fast_eval92/fog_weights.json
nice -n 19 taskset -c $1 $P -B src/fast_eval92/prepare.py $R v7-fast92 sf-fast-sse2 > v7-fast92.prepare.log 2>&1
cd v7-fast92
$P ../src/fast_eval92/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate shelter king_step run slip fogvalue; do $P ../src/fast_eval92/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
