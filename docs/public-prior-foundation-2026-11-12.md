# Full-support public-policy exploration: separate role qualification

V1 action imitation failed its top-three coverage gate. It remains failed and
its test split is consumed. This study does not tune weights, choose another
model from test scores, claim a passing prediction gate or run strength games.
It asks a different, preregistered question: can a weak frozen learned proposal
change search allocation without excluding legal moves or modifying the game
objective? Search retains responsibility for judging the proposed moves.

Use Current seed 95110001, validation-selected epoch36. The second Current seed
is converted and checked for numerical portability only. Selection of the first
seed is fixed, independent of test or diagnostic results. Export both models to
JSON weights and execute the same network with NumPy, avoiding a Torch runtime
dependency in the Python3.14 playing process. Require maximum probability error
against Torch <=1e-5, action-permutation error <=1e-6, positive support for every
legal move, history-plane invariance, and one-thread full-query p95 <=20ms over
320 calls. No fitting occurs.

The exact released Fogitos v5 source and Python controller are the base. A new
native method changes only expansion-path selection. On the exploring player's
real root, choose a proposal with probability .25; otherwise use the existing
selector unchanged. The proposal chooses among ALL root actions and temporarily
bypasses the KLUSS restriction for that single walk. Restore the scope before
returning. Internal decisions use the original selector, with no learned model
for hypothetical opponent histories. The matched Uniform arm has the same .25
allocation and scope bypass, with a uniform distribution. The Learned arm uses
the frozen model's 90% softmax/10% uniform distribution. The remaining75% uses
Misty's existing exploration; equilibrium updates, root sampling, Stockfish leaf
scores, resolving objective and final move selection remain unchanged. Terminal
or exhausted paths may still return no expandable leaf. Full support does not
mean every action is expanded in a finite budget.

Native contracts compare the unchanged frozen binary, exact-source rebuild and
patched rebuild. Mixture zero and the non-exploring role must preserve selection
and RNG behavior. Malformed vectors must be rejected before mutation. Check
sampling frequencies, positive support for zero-regret actions, a real chess
branch outside the KLUSS boundary, scope restoration and unchanged solver
statistics. This method is opt-in; no global default changes.

Eight private prefixes are selected outcome-blind from the audited public
corpus, excluding EVERY group that supplied any teacher row to training,
validation or test. Sort candidates by SHA256("95200001:"+gameID), take distinct
groups at plies24/25/40/41/64/65/96/97, alternating White/Black. Require enough
recorded plies, never a favorable outcome, prediction or belief size. Save exact
game IDs and hashes before execution. All source games still satisfy the frozen
top20-versus-top20 collection rule. The actor receives only observations, own
past moves, and the current private feature object; neither the current action
nor the referee board enters its decision. Current recorded clocks remain model
features; search is an explicitly diagnostic fresh180+2 clock, not a replay of
the historical time budget. Prefix reconstruction is off-clock, bounded at120s.

For each prefix, compare rebuilt Parent, patched-Off, Uniform and Learned at
64 equilibrium iterations with the same seed and beliefs. Require Parent/Off
raw policy, roots, RNG and move fingerprints to match. Empty/incomplete beliefs
are recorded as unavailable with no retry or substitute worlds. Availability
must agree across arms. Require at least6/8 available cases, prior activation
in at least4, and at least one changed fixed-search result between Uniform and
Learned. These are integration/mechanism requirements, NOT a strength gate or
proof that changed moves improve. Any import, provenance, illegal action,
deadline, numerical or parity error stops admission and preserves the failure.

Run on Sketch5 under one source and compute lock, up to8 disjoint four-logical-
CPU lanes, two concurrent Stockfish startups, four Cargo jobs per build,
<=8GiB per worker and<=64GiB aggregate RSS; no GPU is needed for this inference
qualification. Builds/children have600s watchdogs; the study has2hours. Preserve
source, binary and model hashes, raw traces and every attempted row.

A pass permits a separately registered on-policy experiment with inference
charged to each turn, deadline/forfeit safety checks and fresh balanced-color
games against Uniform and frozen v5. It does not automatically launch games,
change defaults, or authorize an arena upload.
