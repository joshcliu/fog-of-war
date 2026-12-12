# Components and provenance

This provisional bot adapts Brian Liou's Misty at commit
`5ba2c31e52868ba79e34e3eb2e042e14847ab4a9`:
https://github.com/brianhliou/misty

The package preserves the selected research controller, native extension,
opening book and Stockfish executable. `package-manifest.json` records their
identities and the exact enabled flags. The controller adaptations and bootstrap
are included as readable Python source. The corresponding Misty native sources,
Cargo manifests and upstream license are under `sources/misty/`; Python engine
sources are under `src/`.

Stockfish's release source, build scripts, authors and license are under
`sources/stockfish/`. The unchanged release executable is `runtime/stockfish`.
Its neural-network weights are embedded in that executable. The source release's
network retrieval script is preserved for reproducibility; the bot performs no
network downloads at runtime.

The package also contains NumPy 2.4.6 and its bundled numerical libraries,
chess 1.11.2 and python-chess 1.999 distribution metadata. Their original
metadata and bundled license notices remain under
`runtime/site-packages/*dist-info/`. The native package initializer is retained.

`vendor/mit-starter/referee.py` comes from the MIT 6.7980 Fog of War starter;
its original headers are retained. This file and the upstream components retain
their supplied notices. This document does not replace their licenses or assert
a blanket license over the combined submission.

Export alone does not establish runtime or arena compatibility. The initial ZIP
is explicitly marked unvalidated. Nothing here uploads or activates the bot.
