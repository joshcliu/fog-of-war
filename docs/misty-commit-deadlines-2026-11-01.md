# Interruptible commit checks — November 1, 2026

V3's first safety game had current compatible boards on all 18 decisions, but
17 emergency choices and 13 internal turn-budget violations. The material and
catastrophe guards scan up to 1000 boards across several moves, including static
exchange recursion, without deadline checks. The next post-guard check then
rejects the entire decision, including already-completed search work. This is a
code-level mechanism; the new study records per-guard timings on the private
failure prefixes to test it directly. The failed 0/1 safety outcome is preserved.

V4 makes each expensive guard atomic and interruptible. It retains the input
move and RNG state when the guard runs out of its existing allowance. Completed
earlier stages survive; partial risk fractions never decide a move. The legal
mask and policy hooks retain their order. Telemetry distinguishes a searched
move with incomplete checks from an emergency move. The tradeoff is explicit:
a searched move without a completed defensive check can still be dangerous.

Validation adds full decisions on many-world private prefixes, atomic rollback
regressions and equal-support 32-root fixed-work parity. V3's native cursor is
unchanged; all published hashes remain separate. Fresh seed ranges are1160101
(diagnostics),1161101–4(safety),1161201–12(screen),1161301–50(confirmation).
Only a complete 24-game screen with15points and clean audits can advance.
Confirmation, independent replication and opponent checks remain required.

Status: dispatched as `sketch5-misty-guarded-v4`; remote build/tests precede any games.

## Remote development reproduction

Build passed in36.54seconds. In the fixed private prefix at ply5 of1151101Black, frozen V3 spent0.848seconds in `_commit_material_check` alone with a0.8second whole-turn allowance; the total decision took1.495seconds and returned an emergency move. At ply3, the two checks took0.259+0.278seconds, total0.981seconds against0.8seconds. These fresh-seed prefix replays diagnose latency; they do not revise the original lost game or count as strength results.

## Mechanism result

All13check groups passed, including186small support comparisons,32startup
trials, atomic move/RNG rollback and identical-support32-root/eight-iteration
parity. Across18matched private decisions, frozen V3 produced8emergencies and
V4 produced0. Eight V4 searched decisions had incomplete guards. All12validation
decisions had multiple current worlds; the development emergency reduction was3.
Maximum diagnostic overrun was0.0001685seconds. These are diagnostic results,
not game-strength evidence. The native cursor files are byte-identical.

The preflight stderr includes a shutdown-time ignored BrokenPipeError from a
file finalizer; process exit was0 and all32referee startup checks passed. Preserve
this warning for audit rather than interpreting it as a game forfeit.

The8fresh safety games are now running sequentially. The existing runner proceeds
to24normal-clock games only after clean safety, and to100confirmation only after
a passing complete screen. Both automations remain paused; default unchanged.

## Safety outcome

The runner stopped after7of8safety games:0W/1D/6L,0.5points,zero forfeits.
Two internal-budget violations at1161104Black plies67/69 triggered the stop;
no normal-clock games launched. There were75emergencies:58Stockfish response
deadlines,15missing-current-support and2late commit deadlines. At ply67 the
material guard immediately cancelled, showing the2.92second delay happened
earlier. A separate frozen-V4 timing trace is registered to locate both paths.

A possible UCI repair is graceful stop/drain instead of killing the evaluator
on a normal turn deadline, but it is not implemented or validated yet. Official
[Stockfish commands](https://official-stockfish.github.io/docs/stockfish-wiki/UCI-Protocol-and-Stockfish-Commands.html#stop) document stop and bestmove; a stopped partial evaluation must never be reused as a completed leaf.

## Frozen-V4 phase trace

Three fresh-seed private replays completed85decisions. The first Black trace
reproduced a normal search-deadline kill during a0.8msStockfish call atply33.
Atply35,restart waited0.435seconds for the new process to answeruci and exhausted
the remaining search budget; the old dead handle remained installed. The next
turn retried from scratch. This directly supports a graceful stop/drain repair.
The three traces had4,2,0emergencies respectively. The late2.92second original
overrun did not recur; its cause remains unresolved. No original score is changed
and no claim is made that timing instrumentation preserves the work completed.
