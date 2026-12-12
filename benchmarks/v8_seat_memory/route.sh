#!/bin/sh
# The private-protocol supervisor supplies the player's color at startup.
set -eu
case "$2" in
    w) export FOGITOS_PRIVATE_MEMORY=1 ;;
    b) export FOGITOS_PRIVATE_MEMORY=0 ;;
    *) echo "Expected playing seat w or b" >&2; exit 2 ;;
esac
export FOGITOS_RELEVANCE_DECAY=1 FOGITOS_TARGET_256=1 FOGITOS_EXACT_BELIEF=1
export FOGITOS_FRESH_GROWTH=joint FOGITOS_ADD_128=0 FOGITOS_OPENING_CARRY=prepared
exec "${0%/*}/brain" "$@"
