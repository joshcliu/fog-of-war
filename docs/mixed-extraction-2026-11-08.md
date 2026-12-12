# Margin-gated mixed-action availability audit

The capture-expansion experiment changed probabilities in 15/19 private
contexts but changed no highest-probability or final moves. That failed its
gate; it is not included here. The distinct question is whether the frozen
parent ever computes a stable, meaningfully mixed policy in the regime where
Obscuro permits mixing.

[Obscuro Appendix C.8](https://arxiv.org/html/2506.01242v2#A3.SS8) allows up to
three stable actions when using Maxmargin with nonnegative margins, and one
action under Resolve. Removed probability mass goes to the top action. Our
frozen parent uses one action throughout. The dormant Misty `select_regime`
function tests the best-minus-second action-value gap, which cannot be
negative, rather than the required per-world margin. Its dormant purification
also renormalizes survivors and filters only after taking the first three.
These source differences were already noted in the November 3 source review;
they are not new experimental wins or active-production bugs.

This study changes no chosen move. An opt-in observer records the exact
Resolve follow/exit state, final modeled opponent values, alternate values and
root strategy history. The proposal allows mixing only when every follow
probability is exactly zero, every freshly computed alternate-minus-current
opponent value is nonnegative within 1e-12, and a nonempty post-half history is
available. It filters stable actions before retaining three, then transfers
excluded mass to the top. This is an availability screen for a future
candidate, not a proof of best-response safety or a reproduction of Maxmargin.
The frozen parent remains Resolve throughout and uses RM+ in its root gadget.

The selection is the fourth numerical game of each color against each of the
five opponents in the closed 120-game Linux cohort. The first eligible searched
decision at or after ply 20 and 50 is selected without inspecting outcomes;
missing or duplicate contexts are not replaced. Only private observations,
recorded own moves and the parent's saved hypothesis boards enter a controller.
These are rerooted fixed-work probes, not reproduction of the original timed
trajectory or recovery of its full belief.

Every context receives frozen parent and observer runs at 64 fixed iterations
with matched fresh seeds 73010101 onward, using the normal 180+2 clock inputs
and five-second ceiling. Full chosen-move, policy, RNG, tree, root, belief,
commit and guard fingerprints must match. Capturing history and reading values
can add wall time; incomplete work, clock errors, evaluator failures or a
fingerprint mismatch stop the study rather than being ignored.

Pure proposal contracts run first. All engineering checks must pass, at least
12 contexts must be available, and at least four must qualify with at least
5% probability on alternatives. Failure closes this hypothesis without added
contexts, threshold changes, games or rerolls. Success only justifies a separate
playing-candidate protocol with its own safety checks, fresh seeds and games.
No strength result or default change follows automatically.

The registered diagnostic uses one Sketch5 lane, two physical cores/four
threads, source/compute locks, 8 GiB address-space limit, 6 GiB sampled process
tree RSS check and no GPU. Wall budget is 40 minutes, individual processes
120 seconds. It uses the existing host-admission thresholds. No native build,
training, new games, arena upload or publication is involved.

Protocol: `benchmarks/plans/sketch5-mixed-extraction-2026-11-08-v1.json`.
Output: `results/sketch5-mixed-extraction-2026-11-08-v1`.
At registration, no diagnostic has executed and no result is claimed.
