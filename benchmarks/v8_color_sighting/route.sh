#!/bin/sh
# The arena gives this seat to the supervisor before either native worker starts.
set -eu
case "$2" in
    w)
        export FOGITOS_EXACT_BELIEF=1 FOGITOS_PRICE_SIGHTING=1
        exec "${0%/*}/brain-white" "$@"
        ;;
    b)
        unset FOGITOS_EXACT_BELIEF FOGITOS_PRICE_SIGHTING
        exec "${0%/*}/brain-black" "$@"
        ;;
    *)
        echo "Unknown Fog of War seat: $2" >&2
        exit 2
        ;;
esac
