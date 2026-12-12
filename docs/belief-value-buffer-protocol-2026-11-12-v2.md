# Buffered telemetry qualification V2: referee shutdown

V1's eight storage contracts and all eight fixed-work comparisons passed. All
24short games then failed data completeness: the referee sends SIGTERM on game
completion instead of closing stdin. Default SIGTERM termination bypassed the
controller's Python finally block, leaving every deferred private stream empty.
The32missing actor streams are preserved. There were zero playing forfeits, but
none of these incomplete streams qualifies for learning. This is a logger
lifecycle defect, not evidence for or against playing strength.

This separate V2 inherits every resource, policy, integrity, logging-time and
stopping rule in [V1](belief-value-buffer-protocol-2026-11-12-v1.md), with one
repair: the instrumentation launcher handles its first SIGTERM by raising
SystemExit(0), allowing the existing controller finally/close to drain its
buffer. A repeated SIGTERM uses normal termination, and the referee's5.5second
cleanup limit and SIGKILL fallback stay unchanged. The frozen bot/referee are
not edited. No off-turn search or writer thread is introduced.

Before actors, a real subprocess contract fills a pending buffer, verifies the
file is still empty, receives the same process-group SIGTERM as the referee,
and must persist exact ordered bytes with exit0 and no stderr within5.5seconds.
The ordinary storage contracts are repeated too. Then eight paired fixed-work
checks use fresh92900001–92900008 seeds;24short games use92910001–92910012,
bothcolors, counterpart+1million. These are fresh validations, not V1 retries.

Require all prior gates, including every charged log<=50ms and all private
records present after referee cleanup. No full corpus, model fitting or playing
integration automatically follows. Preserve V1 and stop/drain on any failure.
