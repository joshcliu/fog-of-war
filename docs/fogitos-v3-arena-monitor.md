# Fogitos v3 arena monitoring

Monitoring began November 5, 2026 after the user requested browser replay and
log review. The separate research and top-player scouting automations remain
paused. `monitor-fogitos-v3-arena-games` checks every 30 minutes and reports
meaningful findings, failures or required input, rather than unchanged status.

## Release and initial check

- Candidate: Misty Idle Budget + combined correctness repair, arena version 3.
- Team ID: `be376c75a2334ec0b6e93a46d7e2a78a`.
- Archive SHA-256: `10e37f77963deda2309aa0220781aac594d98c3e9b221c6bd2c1a3d662b0e7ff`.
- Public leaderboard confirms v3 active and scheduling open.
- Initial snapshot: **0 completed rated games**, no Fogitos game in the running
  snapshot. Therefore no rated replay has yet been watched or analyzed.
- Prior deployment validation: both arena baseline games won, with a warning
  that THP controls were unsupported; no visible game/protocol failure.
- The team submission page currently requests sign-in. No token was accessed.
  New private failure logs are unavailable until signed in; public diagnostics
  and completed replays remain accessible.

## Review method

Query exact played version, verify team ID, and cache completed replays and
public diagnostics by game ID. Request at most once per second. Review losses,
draws, technical failures and unusual clocks first, with representative wins and
both colors. Step through at most four new games per check in the official
browser player and keep a backlog. Examine Fogitos's private observation before
using the full board for post-decision explanation.

Distinguish observed failure from inferred mechanism: public move sequences
cannot by themselves prove belief exhaustion or emergency policy use. Record
critical plies, opponent versions, clocks and replay links. Do not infer that a
move was avoidable merely because the hidden true board reveals danger.

Monitoring does not change the bot or its arena activation, upload packages,
restart experiments, or alter research defaults. Small early samples are not
proof of tournament strength.

## Evidence

- State: `results/arena-fogitos-v3-monitor/state.json`
- Initial games and leaderboard snapshots in the same directory.
- Validation and activation evidence:
  `results/arena-fogitos-v3-submission-2026-11-05/`.
- [Arena games](https://www.mit.edu/~6.7980/fow/?tab=games)
- [Public API](https://www.mit.edu/~6.7980/fow/api.html)

## First seven rated games: one confirmed runtime failure

Latest snapshot: **5 wins / 2 losses**. Against Czechmate v3, Fogitos won as
White and forfeited as Black in [hz1gh3cp](https://www.mit.edu/~6.7980/fow/?tab=arena&game=hz1gh3cp).
The other loss, against HYPOTHERMIA, ended by king capture and has no recorded
protocol failure. Both of those games' diagnostics were inspected; only
hz1gh3cp was visually stepped through during this review.

At ply 15 the official replay shows a visible rook on a1. Fogitos played
8...Bxa1, leaving it up a rook and a pawn (+6 conventional material). After
9.d4 the arena provided the two observations and a 166.024758-second clock.
The process-exit report arrived 0.696 seconds later with no move output.
This is a technical forfeit, not a game-clock timeout or king-capture ending.
A material advantage does not prove a forced win, but the position was playable.

The exact private observation/clock/own-action transcript is preserved in
`hz1gh3cp-private-protocol.json`. The public capture is complete; the smaller
failure excerpt is truncated. Public diagnostics omit stderr and exit status,
so Python exception, native crash and unclassified memory failure remain
possibilities. Belief exhaustion is not established by this evidence.

The official browser player was inspected at plies 15, 16 and 17 in Black POV,
including the rook capture and newly visible pawn on d4. Private stderr
requests a team token; the user was asked to open it without sharing the token
in chat. No code or arena activation was changed by this investigation.

## Authenticated traceback and reproduced EP defect

The private stderr was subsequently opened directly in the official browser,
using the existing team token from the course registration email. The user no
longer needs to open it manually. The token is not stored in these artifacts.
The sanitized excerpt is `hz1gh3cp-private-stderr-excerpt.json` in the monitor
results directory.

The confirmed exception is:

```
ValueError: inconsistent owner/actions in information set 0
```

It originates in `equilibrium_pass_reach_weighted`, propagates through
`solve_multiroot_rust_tree` and `Controller.play`, and exits the wire loop. The
controller's search boundary catches its deadline exception, but does not catch
this consistency exception. The consistency check is useful and must remain:
all hidden states assigned to one player information set need identical available
actions. Silently continuing an inconsistent solve would not be a correction.

The released archive's `correctness/source/src/fow_chess/rules.py:374` uses
`return board.fen()` to send search roots to Rust. This defaults to orthodox
**legal** en passant. Under a hidden pin, that serializer removes an en passant
right even though the capture is legal in Fog of War. The belief serializer in
`p_enum/fen.py` already documents and uses `en_passant="xfen"`; the search boundary
missed the same distinction.

A preregistered, locked local diagnostic used two fixed synthetic pairs (Black
and its White mirror), the exact archived Python serializer, the official fog
referee, and a frozen Mac native counterfactual/private-castling engine. Both
worlds in each pair have identical private observations and legal fog actions.
In the pinned Black world, ordinary FEN drops `e4d3`; the unpinned world retains
it. The native solver throws the exact arena exception. The mirrored White
case drops `e5d6` and throws the same exception. XFEN controls preserve all moves
and observations and complete without error in both cases. The Mac and released
Rust `eq_traverse_reach` function sources were also checked to be identical.
No builds, Stockfish calls, games, candidate source changes or arena changes
were made. The diagnostic itself took approximately 0.10 seconds.

This confirms a defect in the released serialization path and is a strong
explanation for the arena failure immediately after `d2d4`, adjacent to our
pawn on e4. **It is not an exact replay of the failed search**: the arena log
does not contain its sampled root boards or RNG state. The extra material and
ample clock establish a playable technical forfeit, not a guaranteed win.

Evidence: `benchmarks/plans/macos-arena-v3-en-passant-2026-11-05-v1.json` and
`results/macos-arena-v3-en-passant-2026-11-05-v1/{result,source-audit}.json`.

The concrete repair is to preserve fog-compatible EP at the search boundary,
add both-color hidden-pin regressions, and separately validate error containment
that logs/rejects the invalid search and returns a legal current-observation
move instead of killing the process. A new package still needs release tests;
this diagnostic does not change the uploaded v3 or claim improved strength.

## Full survey and prepared repair

The [150-game survey](arena-v3-survey-2026-11-05.md) supersedes the early seven-game
counts above. It verifies all private observations and normal endings, audits
all losses, and distinguishes fallback signatures, hidden-information traps,
and the native tree terminal-boundary discrepancy. The [EP repair package](fogitos-v4-ep-repair-2026-11-05.md)
is validated on Linux but has not been uploaded; v3 remains the arena version.
