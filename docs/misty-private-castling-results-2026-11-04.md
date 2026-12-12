# Private castling-history preflight — November 4

The isolated correction passed all 29 local preflight processes. This is
correctness and mechanism evidence, not a playing-strength result or Linux
validation. Frozen Idle Budget and the live Linux timing cohort are unchanged.

The correction combines the independently checked counterfactual-reach update
with a necessary information-set refinement: each modeled player remembers its
own castling rights. The previous real-game failure merged otherwise identical
positions in which Black could castle in only one. The new key remembers this
private distinction even after both branches lose their rights. It does not
include hidden opponent rights or hidden opponent pieces in the acting player's
information.

Completed checks:

- Fourteen partition controls across both colors, including hidden-information
  controls, blocked castling rights, remembered past rights and rejection of
  changing the partition after a tree has been constructed.
- 216 independent regret comparisons and six invalid-input atomic rejection
  cases, plus native and two fixed-iteration controller default-off parities.
- Four 20,000-iteration Kuhn checks. Final-policy NashConv was approximately
  9.7e-17 and diagnostic averaged-policy NashConv 9.4e-5; game values matched the
  known value with color reversal. The bot still uses its final policy.
- Four paired private-turn checks. The slowest measured corrected native pass
  was 0.205 ms, within the unchanged 100 ms residual limit. Two selected moves
  changed; no downstream value improvement is inferred.
- Four fresh private-history reconstructions of the failed position. Each
  completed exact, untruncated 98-world support and chose a move without a
  partition error. These are new searches of the private endpoint, not reruns
  of the original failed random tree.

The built native module has SHA-256
`b3b66e405056a32354ef71659b59a262c6f27f807693c012d6873cd4b9522dd3`.
The [gate](../results/macos-misty-private-castling-2026-11-04-v1/gate.json)
records source, native-module and individual-result hashes. The preflight
completed at 15:45 UTC. Both preceding failed wire studies remain preserved,
including the candidate forfeit; no old game is replaced.

The next admission step is a separately registered eight-game capped wire safety
study at 30+1 and 180+2. It retains the strict king-scan, clock, provenance and
native-call checks. No automatic strength games, Linux upload or default change
follow this report. The 15+0.1 guard failure remains outside the supported safety
envelope and has not been repaired by this change.
