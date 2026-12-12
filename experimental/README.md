# Experimental work

| Area | What you will find |
| --- | --- |
| [Design proposals](designs/) | Dated designs for retaining hidden-history evidence and reusing prior computations. Each document states the evidence and implementation status at the time it was written. |
| [Later arena candidates](arena-candidates/) | The RC19 and RC20 configuration files from the v12 research series. RC20 completed its checks and stayed off the arena. The decision and match evidence are in the [December notebook](../benchmarks/arena_route/GREEK_GIFT_TALK.md). |
| [Research players and models](../research/) | Belief tracking, self-play, learned policies, search, and recovery implementations. |
| [Experiments and preregistrations](../benchmarks/) | The executable studies, including failed and stopped runs. Their historical paths are used by imports, protocols, and source hashes. |
| [Specialist checkpoints](../submission/) | Frozen v7-era opponents and auxiliary studies, alongside labeled submission sources. The [release index](../releases/README.md) identifies the builds that actually played in the arena. |

To determine whether an idea improved play, consult the dated result for its opponent, color pairing, sample size, and clock. A package or a passing replay diagnostic alone establishes only that a candidate was built or exercised.

The [research package inventory](checkpoints.json) records local ZIP names, byte sizes, and SHA-256 hashes for non-release builds. The [RC20 Linux package](https://github.com/joshcliu/fog-of-war/releases/download/course-archive-2026-12/fogitos-v12-rc20.zip) is preserved as an experimental checkpoint.
