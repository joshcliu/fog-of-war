# Misty v2 RC1 — frozen Idle Budget checkpoint

This release candidate packages the already tested Misty Idle Budget policy.
It combines the system-allocator native engine, bounded private belief tracking,
all-game resolving, coalesced knowledge-set scans, deadline/commit protection,
existing king/material guards, five-second clock-scaled timing, and continuation
of unfinished empty-belief updates within unused time. It adds no new evaluator,
weighted sampler, emergency repair, expanded tree, or solver correction.

Historical Linux scores: 19/24 against frozen Adaptive and 15/24 against resolving
Misty v1. These are exploratory screens, not confirmation or universal superiority.
This directory is a launcher template until the separately audited runtime payload
is exported. Read package-manifest.json and validation results before deployment.

Launch with `bash run.sh`; development accepts `--seed` and `--metrics`.
The payload requires Linux amd64 CPython 3.14, AVX2 and the included dependencies.
All engine and controller payloads are preserved byte for byte. The deployment
bootstrap disables transparent huge pages when supported; EINVAL on the initial
query is explicitly reported as unsupported, not as verified disabled. Native
Linux tests do not establish the exact course gVisor/Python 3.14.8 compatibility.

No automatic upload or activation. Keep research baselines unchanged.
