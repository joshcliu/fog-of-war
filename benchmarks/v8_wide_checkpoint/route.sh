#!/bin/sh
set -eu
export FOGITOS_EXACT_BELIEF=1 FOGITOS_TARGET_256=1 FOGITOS_ADD_128=0
export FOGITOS_FRESH_GROWTH=joint FOGITOS_FRESH_DEPTH_AUDIT=1
case "$2" in
    w) export FOGITOS_WIDE_WHITE_SIGHTING=1; worker=brain-white ;;
    b) unset FOGITOS_WIDE_WHITE_SIGHTING; worker=brain-black ;;
    *) echo "Unrecognized playing seat" >&2; exit 2 ;;
esac
exec "${0%/*}/$worker" "$@"
