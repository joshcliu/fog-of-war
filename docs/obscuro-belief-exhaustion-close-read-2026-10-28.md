# Obscuro, search-particle depletion, and our operational fallback

The question is whether the paper has a special way to play after it has lost
every compatible board. The documented design instead preserves an exact source
from which depleted search particles can be replaced. Our research controller
relaxes that preservation requirement under resource pressure.

## Primary-source reading map

- [Obscuro, Section 3](https://arxiv.org/html/2506.01242v2#S3): full possible-position set P versus sampled search roots.
- [Appendix C.1](https://arxiv.org/html/2506.01242v2#A3.SS1): replenish insufficient search roots from P without replacement.
- [Section 5](https://arxiv.org/html/2506.01242v2#S5): reiterates entire-state-set storage; opponent-guided sampling is future work.
- [Appendix D, footnote 20](https://arxiv.org/html/2506.01242v2#A4): AI-versus-AI search limits exclude position enumeration. This does not establish that human matches ignored clocks.
- [Predecessor, Algorithm 15](https://arxiv.org/html/2106.06068#A4.SS3): keeps full I separately from searched I-prime; explicitly handles empty I-prime and adds samples from I minus I-prime.

I found no specified operational policy in Obscuro for a genuinely empty exact
P, an enumeration timeout, or memory exhaustion. That is an absence in the
paper's description, not proof its unpublished implementation had no safeguards.
Resolve versus Maxmargin is a search-objective choice, not our emergency move rule.

**Later reading:** the author's 2025 thesis adds an information-seeking penalty
intended to control belief growth. See the [literature update](fow-literature-update-2026-10-28.md)
for the formula and version caveat. This supplements the paper-only account above.

## Why an exact set cannot naturally become inconsistent

This is a deduction from exact filtering, assuming correct rules and observations:
the initial real position is represented; applying our actual move preserves it;
enumerating every legal opponent move includes the move actually made; matching
the actual observation cannot remove the actual resulting board. Thus the real
position remains in the exact set by induction. An empty exact set is a signal
to investigate rules, input, or implementation. A finite sampled approximation
does not have that guarantee.

For a small example, suppose the feasible alternatives are A, B, C, while a search
has only examined A and B. A new observation rules out A and B. If C is still in
the persistent set, it supplies a new root. If resource pruning already erased C
from that set, filtering the retained sample yields nothing. Searching the same
two discarded hypotheses more deeply cannot restore C.

In a real update, each old hypothesis first branches through possible moves;
the letters here stand for those resulting compatible histories, not static
boards held unchanged between turns.

## What the frozen auxiliary-recovery parent actually does

These references identify the frozen binary's source, not a newer experimental
working tree. All paths below are under
`results/sketch5-aux-recovery-2026-10-27/candidate/`.

| Code | Behavior | Consequence |
| --- | --- | --- |
| `native/adaptive.hpp`, `Agent::reduce`, lines 214–233 | Keeps at most the configured 4,096 states, possibly fewer under resource pressure. | Approximate support can omit the true history. |
| `Agent::choose`, lines 260–282 | Updates under the shared belief allowance; deadline/capacity failure triggers reduction and a retry capped at 50ms. | Failed retry marks the main belief depleted even if it was not proved mathematically empty. |
| `Agent::choose`, lines 292–302 and `native/aux_rescue.hpp` | A valid, current auxiliary model can restore checked states and reset search. | Recovery is possible but finite model support can also have lost the needed history. |
| `Agent::choose`, lines 314–339 | Search can fail to return a usable result before its deadline. | A fallback can occur with nonempty belief; it is not a synonym for contradiction. |
| `native/adaptive.hpp`, `Fallback::scores`, lines 64–86 | Scores legal moves from visible evidence, captures, positions, visible attacks and repetition. | Maintains legal play, but has much less hidden-threat information than belief search. |

The completed 100-game run recorded 24 auxiliary recoveries and 224 fallback
decisions out of 4,292. These are properties of our approximation and controller,
not evidence of the original paper's fallback rate.

The engineering distinction to preserve is **unprocessed versus disproved**.
A deadline is not evidence that a board is impossible. Preserving a resumable
frontier can avoid erasing possibilities, but it still needs a safe decision
policy when the frontier has not caught up to the current observation. Earlier
exact/backlog studies in this repository did not establish stronger play; this
reading does not reverse those negative results.

## Independent risk-guard test

The [registered protocol](../benchmarks/plans/sketch5-aux-risk-guard-2026-10-28.json)
tests the existing `--risk-guard 0.05` on this parent, against the same parent
with the guard off. It does not repair belief exhaustion. It addresses a
different observed issue: some losing moves exposed the king even though safer
alternatives existed across the represented support.

Remote job: `sketch5-aux-risk-guard-v1`. Eight safety games precede 24 normal-clock
games. Both sides use the same frozen binary; no default change or automatic
confirmation. Consult current progress after fetching, rather than treating this
dated report as a live status signal.
