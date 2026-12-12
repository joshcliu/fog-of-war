# RC13 half-second clock validation

This trial uses the castling-fixed release for both clock policies. At the same 180-second bank the challenger can search for up to 8.0 seconds after the belief update and stock RC13 for 7.5 seconds. Both use the same 180+2 match clock. A different search budget can change later positions and bank balances.

The 400 direct games ask which clock wins the matchup between the two RC13s. Separately, each clock plays 400 games against submitted v10-RC19, 200 against v9-RC3 and 200 against v8-RC2. The two policies face the same color and random streams on each field comparison. Each panel starts from the ordinary initial board. Standard starts can develop into different openings. The 12 earlier short-clock checks for this trial are qualification only.

The two primary measurements are direct points and the difference in field points, weighted 50% v10 and 25% each v9 and v8. A positive verdict needs both 95% intervals to clear their respective baselines, at least a two-percentage-point observed improvement in each, and the transfer and clock checks in the protocol. Outright wins against v10 are reported separately. With the seed-pair variance observed in the earlier screens, the estimated 95% half-width for weighted field uplift is about 4.1 percentage points. The actual interval will come from the fresh games.

At 19:10 UTC on November 30 the qualification had passed all 12 games and the detached controller had launched the first 24 full-clock games. [Verified start](../../../../../results/arena-route/rc13-clock-validation-20261130-v1/strength-start.json)

At the user's request the capacity limit was raised to 64 concurrent games on November 30. Each game still gets two physical cores and four logical CPUs, pinned on one NUMA node at 180+2. The dispatcher leases idle lanes on both nodes. Other host workloads can reduce actual concurrency. The handoff started after 205 verified games with 24 existing games in flight. Per-game seeds, outputs, and the original schedule are retained. The progress command below follows both dispatchers. [Capacity amendment](../../../../../results/arena-route/rc13-clock-validation-20261130-v1/capacity-amendment.json)

All 24 inherited games finished and passed validation. At 20:26 UTC the expanded controller had recorded 276 unique completions with zero forfeits or worker errors, and 54 games were running on 216 distinct hardware threads. [Verified whole-host receipt and paired standings](../../../../../results/arena-route/rc13-clock-validation-20261130-v1/whole-host-live.json)

From the arena-route checkout, read the live ledger summary on an existing authenticated connection with:

```sh
python3 benchmarks/arena_route/tools/remote.py 'cat /mnt/md0/jcliu/fow-arena-route/runs/rc13-clock-validation-20261130-v1/progress.json'
```

The controller writes its verdict and paired intervals to `decision.json` beside the progress report when the fixed sample finishes. It preserves referee replays, both private logs and a verified result row for each accepted game. [Protocol](protocol.json) · [Frozen dispatch and launch receipt](../../../../../results/arena-route/rc13-clock-validation-20261130-v1/dispatch-receipt.json) · [Precision estimate](../../../../../results/arena-route/rc13-clock-validation-20261130-v1/planning-precision.json)
