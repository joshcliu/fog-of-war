#!/bin/bash
cd /mnt/md0/jcliu/fow-arena-route
PIN="nice -n 19 taskset -c 108-127,236-255"
LIST=$(for d in runs/v12* runs/v12mix-none; do [ -f $d/rows.jsonl ] && [ $(wc -l < $d/rows.jsonl) -ge 150 ] && case "$d" in *spar*|*truth*|*smoke*|*mix*) ;; *) echo $d;; esac; done)
SPAR=$(for d in runs/v12*spar* ; do [ -f $d/rows.jsonl ] && [ $(wc -l < $d/rows.jsonl) -ge 150 ] && case "$d" in *smoke*|*mix*) ;; *) echo $d;; esac; done)
$PIN python3 -B fog_value/extract.py fog_value/arena 8 arena runs/arena-replays-2026-12-06 runs/arena-replays-2026-12-07 runs/arena-replays-2026-12-09 runs/arena-replays-2026-12-10 runs/arena-top10
$PIN python3 -B fog_value/extract.py fog_value/spar 12 study $SPAR
$PIN python3 -B fog_value/extract.py fog_value/own 12 study $LIST
echo extract-done $(date -u +%H:%M:%S)
