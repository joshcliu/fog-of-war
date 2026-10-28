# How the incumbent works

The incumbent is a persistent C++ agent playing capture-the-king Fog of War
chess. It receives its own pieces and visible enemy squares, not the hidden board.
There is no ordinary chess check/checkmate restriction. The official referee in
`vendor/mit-starter/` defines legality, visibility, clocks, and termination.

## One decision

1. **Consume private history.** Apply our recorded move and new observations to
   the belief pool. Expand possible enemy moves and keep successors consistent
   with the observations. Every state includes pieces, side to move, castling,
   and en passant state.
2. **Choose search roots.** Sample compatible full boards from that pool. The
   incumbent requests up to 256 roots; its construction-cost estimate can reduce
   the target when time is short. The pool can contain far more boards than search
   uses. A root is a plausible world, not a move or a separate bot.
3. **Build and solve a local imperfect-information game.** Simulate actions and
   observations, group nodes by the player's private history, and update mixed
   strategies with predictive regret matching. Information sets prevent a player
   from choosing a different action merely because the simulator knows hidden
   truth. Search reuses prior work through its history and subgame machinery.
4. **Evaluate leaves.** Apply FoW-specific terminal handling first. For remaining
   leaves, ask Stockfish 14 for depth-one MultiPV scores on the complete hypothetical
   board, convert centipawns through `tanh(cp / 600)`, and use those values in search.
   FoW castling needs special handling because orthodox Stockfish can omit it.
5. **Return an action before the clock expires.** Use the solved mixed policy when
   available. Otherwise use the observation-only fallback described below. Record
   the action actually played for the next belief update.

Stockfish sees a **hypothesized complete board**, not a partially empty observation.
The final move comes from solving across sampled worlds and information sets; we
are not picking the most favorable hypothetical board and pretending it is true.
Stockfish's orthodox positional value is still an approximation to FoW value.
A depth-one leaf evaluation also does not mean the entire outer game search has
only one ply.

## Three quantities that are easy to confuse

| Quantity | Frozen Adaptive setting | Meaning |
| --- | --- | --- |
| Main pool capacity | 1,000,000 successors | Enumeration resource ceiling, not a promise to keep every possible history forever |
| Retained pool after reduction | At most 4,096, further bounded by capacity and time | When an update cannot finish, reduce the pool and retry |
| Search root target | Up to 256 | Worlds used to initialize local search |

An optional **modeled belief** is a separate weighted particle tracker, activated
by experimental flags. It is not enabled in the frozen incumbent. Later candidates
raised its particle count to 4,096 and/or raised the root ceiling to 4,096. Those
are distinct parameters and should never be described as one “4,096-board bot.”

The main pool is exact only until resource handling discards alternatives. Once
reduced, a perfectly legitimate future observation can contradict every retained
state. This means our approximation lost the actual trajectory; it does not mean
the observation or game is impossible. Raising search breadth alone cannot repair
missing belief support.

## Time allocation and fallback

With remaining bank `R` and increment `I`, the frozen research controller allocates
roughly `I + R / 35` seconds to the whole decision, clipped to keep a reserve.
The belief phase normally receives 35% of this budget. The **35 ms** allowance
mentioned in older notes belongs to the optional modeled tracker, not the entire
main belief update. A reduced-pool retry has a separate ceiling of 50 ms.

Root construction and finalization also cost time. The incumbent's main search
loop targets at most one second. This differs from the later opt-in adaptive-time
candidate, which used `I + R / 60` and allowed a longer loop after construction.
That candidate completed its screen at 12/24 and was not promoted.

A fallback is a precomputed legal move scored from visible/private evidence:
visible captures, development, promotion/castling, repetition, and penalties for
visible attacks on the king or destination. It does not reconstruct hidden pieces.
It can occur because belief support is empty, an update is unfinished, search did
not publish a usable policy before its deadline, or the clock is critically low.
These reasons are distinct in diagnostics. A fallback avoids an invalid move or
forfeit but can be strategically poor, especially against a hidden attack.

## Current independent storage experiments

The new `--belief-storage exact|backlog` candidate is copied from the frozen Linux
incumbent and changes belief maintenance only:

- **Exact:** retain all compatible support and resumable enumeration progress.
  A capacity limit stalls explicitly; it must not masquerade as an empty posterior.
- **Backlog:** retain deferred parent boards and replay subsequent private evidence
  to produce current descendants. Target 1,000 current boards and refill from
  older work below 30, adapting StrangeFish2's saved-backlog mechanism.

Neither arm includes the earlier 4,096-particle, auxiliary-recovery, anytime,
adaptive-time, or learned-policy changes. Both keep depth-one Stockfish, 256-root
search, and the incumbent clock controller. The [implementation note](belief-preservation-implementation-2026-10-27.md)
explains the adaptations and fidelity limits.

## Code reading order

Read the frozen incumbent versions after [restoring evidence](artifacts.md) to
understand the exact benchmark; use the working versions for ongoing development.

| File | Responsibility |
| --- | --- |
| `native/obscuro.cpp` | Protocol, CLI flags, engine lifecycle |
| `native/belief.cpp` | FoW rules and compatible-state pool |
| `native/adaptive.hpp` | Turn controller, reductions, fallback, experimental integration |
| `native/search.hpp` | Information sets, regret matching, root/subgame search |
| `native/runtime.hpp` | Stockfish process protocol, deadlines, scoring |
| `native/sampling.hpp`, `native/knowledge.hpp` | Sampling and optional belief heuristics |
| `benchmarks/reference_match.py` | Referee-driven paired matches and metadata |
| `benchmarks/belief_preservation/` | Current isolated storage mechanisms and oracle audits |

The referee's full state is legitimate for running and auditing a game. Bot inputs
and learned-policy features must remain private observations and own history.
