#!/bin/bash
set -eu
cd -- "$(dirname -- "$0")"
sha256sum --check SHA256SUMS
chmod +x bin/obscuro bin/stockfish14 run.sh
