#!/bin/sh
# Both supervisor roles receive the player's actual seat.
set -eu
case "$2" in
    w)
        export FOGITOS_TARGET_256=1 FOGITOS_ADD_128=0 FOGITOS_FRESH_GROWTH=joint
        export FOGITOS_EXACT_BELIEF=1 FOGITOS_FRESH_DEPTH_AUDIT=1 FOGITOS_WIDE_WHITE_SIGHTING=1
        exec "${0%/*}/brain-sighting" "$@"
        ;;
    b) exec "${0%/*}/color-brain" "$@" ;;
    *) echo 'Unknown Fog of War seat' >&2; exit 2 ;;
esac
