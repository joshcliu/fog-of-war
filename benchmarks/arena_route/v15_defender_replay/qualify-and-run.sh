#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
release=/mnt/md0/jcliu/fow-arena-route/release/v12-rc18.zip
python=/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python
echo "29e10345b398aa8626c0fad50b8b5592195ea7cbfb8877e15807e4c2b72a8ab8  $release" | sha256sum --check
mkdir package
unzip -qq "$release" -d package
(cd package && sha256sum --check SHA256SUMS) > release-check.log
cp observer.hpp package/native/
"$python" -B instrument.py package
taskset -c 80,208 c++ -O3 -std=c++17 -pthread package/native/brain.cpp -o package/bin/audit-brain
sha256sum package/bin/brain package/bin/audit-brain package/model/* instrument.py observer.hpp replay.py dispatch_replays.py protocol.md > audit-hashes.txt
exec "$python" -B dispatch_replays.py
