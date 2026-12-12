# Carry probabilities in the main compatible belief

This is the proposed next architecture investigation, not a registered strength
experiment or a promoted component. The latest anytime study produced broader
trees and retained completed decisions, but scored 11/24 against v5. Many
material-losing replies were represented; more computation alone does not
correct a wrong distribution over hidden possibilities.

The previous history-weighting experiment is already closed: 12/24 for weighting,
12/24 for deep-first scheduling and 10/24 combined. Its 96-particle secondary
filter projected mass onto similar layouts among preselected roots. It often
emptied, and closeness of layouts does not establish shared history. Do not
rerun or relabel that failed experiment. The new hypothesis is to retain mass
on the same replay-valid states the native main enumerator actually advances.

## Meaning of a weight

Starting at the known initial state, hold our recorded actions fixed. For each
hidden opponent move, multiply incoming mass by an explicit normalized policy
probability from the hypothetical opponent's own observation. Condition on
every observation we actually received. When different paths reach an identical
state at the same event index, add their mass. A weighted state is therefore
supported by a complete legal path, not invented to match the current view.

First implement the probability mechanics with a known uniform legal policy.
The behaviorally informed variant may use the existing frozen private-view
move model with its declared uniform support mixture. A memoryless private-view
prior estimates a posterior under that assumed opponent policy; it is not a
claim to model human memory or all opponent strategies. If a later prior uses
memory, that memory must become part of the state before paths may be merged.
Never evaluate opponent choices using hidden referee information.

Crucially, normalize over all opponent legal actions *before* filtering by our
next observation. Renormalizing each parent's surviving children separately
would erase the observation's evidence about which parent was likely.

## Interruptions and transpositions

The current cursor merges repeated state/event work by taking the minimum
unfinished move offset. That is valid for set union but would double-count
probability if weights were simply added. A weighted implementation needs
explicit incoming, propagated and pending mass.

One possible representation freezes an incoming mass increment when service of
a state begins. The resumable successor cursor distributes exactly that frozen
increment. Mass arriving later remains pending for a separate generation; it
must not be silently included in already processed successors. Each child
receives its contribution once. Event indices make the history graph acyclic
even when chess positions repeat. Completed contributions and remaining cursor
progress survive deadlines. Rescaling an event layer must include all pending
and in-flight masses, or use a consistent log-domain representation.

Only complete current endpoints may be returned as boards. A partially explored
frontier does not provide a normalized posterior over the full belief: report
that coverage limitation explicitly. Retaining a finite subset also loses mass
and potentially the truth. It must remain labelled approximate; do not invent
inclusion probabilities for the existing hash-based truncation. Recovery and
finite-memory pruning remain separate problems.

## Search interface and qualification

Sampling and solving must apply mass once, not twice. For example, weighted
sampling with replacement can give each draw equal solver weight; duplicate
draws then encode mass. Alternatively, a separately specified proposal needs
its correct importance weights. Changing a Resolve gadget's follow probability
is not an interchangeable way to inject root belief mass.

Before games, a frozen component protocol must verify against an independent
exact reference: mass conservation, observation likelihood, deterministic own
moves, converging paths, late-arriving mass, repeated positions, castling and
en-passant state, and pauses at every successor boundary. Disabled behavior
must match the original. Exhaustive results must be independent of scheduling
and slice sizes. All published paths must reproduce the full private transcript.

Then measure cost and actual support on fresh grouped private histories at the
same clocks and memory budget. Report time to current endpoints, completed
mass updates, retained support, effective sample size and hidden-piece/king-risk
prediction. Prediction comparisons must use common supported states as well as
reporting missing truth separately. The model's prior predictive gains do not
qualify this new inference system automatically. Set exact prospective gates,
fresh cases and seeds before running that study. No new seeds or jobs have been
allocated in this design document.

If the inference/cost gate passes, test the complete player against frozen v5
and historical opponents. Keep the existing complete-screen and confirmation
standards. If exact mass propagation consumes the useful search clock or the
prior worsens danger forecasts, preserve the failure and do not promote it.
