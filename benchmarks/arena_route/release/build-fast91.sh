#!/bin/bash
# Build worker fast91 on Sketch5 (pinned to the cores given as $1): fast90 (fog shelter, corrected king-step floor,
# runner terms) plus the unanswered check (fast_eval/slip_install.py: FOW_SLIP with FOW_LEAF_SILENT). Reports the hash.
set -e
R=/mnt/md0/jcliu/fow-arena-route; P=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
cd $R
[ -e v7-fast91 ] && { echo "v7-fast91 exists"; exit 1; }
[ -e src/fast_eval91 ] && { echo "src/fast_eval91 exists"; exit 1; }
cp -r src/fast_eval90 src/fast_eval91
cp src/slip_install.py.v1 src/fast_eval91/slip_install.py
nice -n 19 taskset -c $1 $P -B src/fast_eval91/prepare.py $R v7-fast91 sf-fast-sse2 > v7-fast91.prepare.log 2>&1
cd v7-fast91
$P ../src/fast_eval91/castling_install.py native
for step in posterior adjust even model model_cut piece attack attack_ramp trap trap_count line_veto no_repeat piece_aversion piece_net piece_floor piece_promo leaf_blind deep_gate deep_dump deep_even deep_sample mirror leaf_hide recipe_gate see_gate shelter king_step run slip; do $P ../src/fast_eval91/${step}_install.py .; done
nice -n 19 taskset -c $1 c++ -O3 -std=c++17 -pthread native/brain.cpp -o bin/brain
sha256sum bin/brain
echo BUILD-OK
