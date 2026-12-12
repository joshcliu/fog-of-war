# Fog of War research update — October 28, 2026

## What “state of the art” currently supports

Obscuro remains the strongest directly validated, published general Fog of War
engine found in this search. This is a literature-search conclusion, not proof
that no stronger private or competition engine exists. Our Adaptive bot and the
community ports below are independent implementations; beating one does not
establish a win over the authors' Obscuro.

The [ICLR 2026 paper](https://proceedings.iclr.cc/paper_files/paper/2026/file/9705eec26e511d7844a591ce10c33a3f-Paper-Conference.pdf)
reports 85.1% points over 1,000 games against its prior research baseline and
16 wins / 4 losses against the then top-ranked human. Its human match used 3+2;
AI comparison search budgets excluded enumeration. Neither the opponents nor the
hardware match our local research tournament. Those results establish its
published claim, not a current universal rating.

Search covered the authors' paper and thesis, newer citing work, 2026 game-solving
reading lists, public FoW implementations and a recent Stanford course project.
Some OpenReview pages required browser verification; accessible arXiv versions
and official proceedings were used instead. No original-Obscuro executable or
newer matched head-to-head victory was verified. No external engine was run.

## Findings and their limits

### An important addition to the belief-maintenance explanation

[Zhang's August 2025 thesis, Section 3.8.1, printed pages 47–48](https://csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-25-121.pdf#page=74)
describes replenishing search roots from an exact compatible set. It also gives
root action a penalty `2^(-H(a)) * |I| / M`, with `M = 10^7`, where H is next
observation entropy under uniformly sampled roots. The stated purpose is avoiding
belief-maintenance memory/time overload by encouraging information acquisition.
This detail is absent from the 2026 paper text inspected here; do not assert
unchanged deployment parameters across versions. Native source inspection found
no equivalent explicit entropy/size penalty in our frozen auxiliary parent.

### Misty: an independent implementation with useful failure reports

[Misty's author report](https://brianhliou.com/posts/misty-fog-of-war-engine/)
(September 29, updated October 15, 2026) describes a Python/Rust Obscuro-inspired
engine, with documented deviations and human-game telemetry. It is useful as a
future independent opponent, but supplies no matched victory over original
Obscuro. Its [open belief-loss issue](https://github.com/brianhliou/misty/issues/10)
reports sampling above a 16-million-position cap, loss of the real position in a
game, and no implemented transcript-replay recovery. This independently
illustrates the support-loss mechanism. It does not show that replay recovery is
fast enough or improves strength; our failed exact/backlog studies still count.

### Opponent priors: better measurements, still no strength proof

[opowell/obscuro-chess](https://github.com/opowell/obscuro-chess) fits a move prior
to Fog of War human games and uses it to sample roots. Its dated August 16 note
reports improved held-out move accuracy after increasing exact-belief resource
limits. The author explicitly distinguishes true-board Stockfish centipawn loss
from Fog of War strength and leaves a sufficiently powered strength comparison
outstanding. Earlier diagnostic numbers were invalidated by a replay bug.
This is a relevant implementation comparison, not an established successor.
Our prior source audit is recorded in [reproduction fidelity](obscuro-fidelity.md).

### Equilibrium refinements: a plausible solver-level improvement

[Kubíček, Lisý and Sandholm, January 2026](https://arxiv.org/html/2601.17131)
show that different equilibria of the auxiliary subgame can perform differently
in the original game. Their sequential refinement uses a prior and modifies CFR
or a sequence-form LP. Tests cover Goofspiel, Leduc and Liar's Dice; they do not
report FoW games or an Obscuro comparison. This is distinct from simply weighting
root samples by an opponent model. Applying it to our approximate, knowledge-limited,
deadline-limited search requires a separate derivation and validation.

### LAMIR: learned abstraction, rather than enumerating everything

[Kubíček and Lisý's LAMIR](https://arxiv.org/html/2510.05048), published at
ICLR 2026, learns compact game representations and dynamics for subsequent
imperfect-information search. The large-game results are against RNaD in
imperfect-information Goofspiel, not Obscuro or full FoW chess. It is a credible
longer-term direction for compact belief search. The paper explicitly warns that
abstraction can introduce imperfect recall; its stated convergence conditions
do not generally cover Dark Chess. It is not a ready replacement for our belief
backend, nor a justification for an unbounded GPU training run.

### Other FoW-specific work

[Gehnen and Stannat, January 2026](https://arxiv.org/html/2601.18813v1) analyze
queen/king and rook endgames with hidden moves. The constructions assume an
initially known opposing king location and ignore draw rules. They may inform
endgame controllers, but cannot be imported as guaranteed wins under MIT's
repetition and fifty-move rules.

A [Stanford Spring 2026 project](https://cs224r.stanford.edu/projects/pdfs/Sandeep%20Sethuraman%20Kuba%20Hashemian%20Leon%20Junliang%20Liu%20submission_416267121/CS224R_Final.pdf)
combines a recurrent PPO action prior with shallow search. An inference-time
information bonus modestly outperformed its plain search baseline; information
reward during training did worse. Its limitations include a single training
seed, primarily White-perspective training and frequent capped draws. It does
not compare against Obscuro. Treat it as hypothesis support, not robust evidence
that any information bonus improves our engine.

## Recommended next research, after the current guard study

My first choice is **preventing computationally expensive uncertainty through move
selection**, before another increase in stored boards. This is a new hypothesis;
our previous storage-only failures do not establish its answer either way.

For example, suppose two tactically similar moves produce different observations
across 4,096 current hypotheses. One keeps them indistinguishable; the other
separates them into eight equal observation groups. Under this simplified uniform,
deterministic-observation example, the latter leaves 512 alternatives after seeing
the result. That can improve both the next decision and its update cost. Merely
revealing more squares need not distinguish any hypotheses.

A bounded diagnostic should therefore:

1. Use authentic private-history snapshots before expensive updates, plus controls
   where the belief remains small. Estimate how each legal move partitions current
   hypotheses by the observation the player would actually receive.
2. Record tactical value/risk, entropy, predicted retained support, enumeration
   work and elapsed overhead separately. Entropy-derived effective support is not
   generally the same as expected surviving cardinality. An approximate 4,096-board
   sample is not the size of the exact compatible set.
3. Compare proposed choices under a fixed total turn budget. Keep tactical king
   safety and correctness checks; avoid rewarding information at any cost. Full
   boards may audit outcomes afterward but must not enter the decision rule.
4. Preregister one formula and its safety/diagnostic gates before fresh balanced
   games. A tactical tie-break adaptation must be labeled as our adaptation, rather
   than a faithful reproduction of the thesis penalty. It cannot demonstrate
   strength merely by reducing belief size.

Second priority is a small analytically checkable solver-refinement prototype,
testing behavior at low-reach information sets before any full-game comparison.
An independent Misty baseline would help detect overfitting to our incumbent,
after auditing rule differences, protocol, licensing and matched resources.
LAMIR is a larger separate research project; endgame controllers depend on finding
enough actual conversion failures to justify their scope.

This update changes documentation only. The registered risk-guard screen remains
unchanged, no new job has launched, and both automations remain paused.
