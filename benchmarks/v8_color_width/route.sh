#!/bin/sh
# The existing supervisor passes the actual playing seat as its second argument.
set -eu
case "$2" in
    w) export FOGITOS_ADD_128=0 ;;
    b) export FOGITOS_ADD_128=1 ;;
    *) echo 'Unknown Fog of War seat' >&2; exit 2 ;;
esac
export FOGITOS_TARGET_256=1 FOGITOS_FRESH_GROWTH=joint FOGITOS_EXACT_BELIEF=1 FOGITOS_FRESH_DEPTH_AUDIT=1
exec "${0%/*}/brain" "$@"
