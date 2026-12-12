# RC21 matched-work continuation study

The prefatory audit, including its 13-of-128 gate and seed reservations, lives in [the stock study](../rc21_paired_expansion/protocol.json). This directory supplies private, same-state laboratory forks. The conditional native expansion strategy has a separate installer. There is no queue or dispatch entry here.

## Admission and comparison

Use the complete stock decision and its verified ledger. Both release ZIPs and the proven game/fork controller are fingerprinted. Build into a fresh directory, verify the package against its own frozen release on the historical fixed-work fixture, then run same-action twins in both colors. The two stock private observers, repetition stack, clock banks, search trees, cache keys, and candidate/standby workers are preserved. The snapshot helper restarts both branches' external Stockfish and prior processes. It retains native caches and restores each prior's private history. Linux page sharing makes this feasible. The restore takes place outside the simulated game clock.

Collect 32 standard-start seed families, each as White and Black. The target seed is 4,214,000,001 plus its zero-based family index. The frozen v10 opponent uses the same seed plus 1,000,000. At eligible mismatches inspect independent COW clones of the ordinary target seat's **same completed stock search**. Continue down the stock game until the first disagreement. For each earlier agreement or incomplete comparison the ordinary committed move stays in the prefix. Keep counts of every eligible, incomplete and unavailable snapshot. A game with zero disagreements contributes zero to the unconditional paired point difference.

Each native comparison receives identical positive targets for **whole menus actually published** and **completed solver iterations**, and the same deterministic proposal seed. A failed expansion attempt earns no credit. Agree on a single proposal and check its provenance before reading outcomes. For the sampled world and the two chosen own actions, measure whether the same opponent reply has a terminal result or expanded ordinary follow-up on each side. A high branch count from another board cannot stand in for coverage here.

When moves differ, fork both ordinary seats again from the pristine parent. Force the two returned moves on separate branches, then play ordinary RC12c and v10 to the terminal result. Each turn sends only that seat's private observations, own move feedback, and bank. Both forced branches start with the exact position, private histories, path counts, cache and banks. Debit the larger of the two measured comparison wall times to both banks before adding the normal increment. This measures the value of the selected action at matched time. The prospective full-match study must independently charge the intervention's actual cost and include its effect on carried search.

Run four paired continuation streams per disagreement. The target suffix seeds are 4,217,000,001 + 4 × (2 × family index + target color index) + repetition index, with White indexed zero. The opponent uses the same offset as above. Each cloned native worker explicitly reseeds its future streams, records a draw from a copy of its generator, and preserves the original overflow ranks and in-progress private history. The supervisor has no decision RNG; it reports the live worker or its seeded standby. Both arms must match on pre-fork signatures and post-fork stream previews. Worker failures and forfeits stop the origin after saving evidence. Repetitions are clustered within opening family for scoring.

## Conditional native interface

The research installer must expose `install(package_dir)` and include the qualified read-only stock audit on RC12c. It must preserve the packaged default action with the laboratory protocol inactive. An individual comparison is requested between ordinary turn messages:

```text
LABWORK <paired|independent> <publishedMenus> <completeSolverUpdates> <proposalSeed>
```

The JSON receipt contains `mode`, `proposalSeed`, `originKey`, `proposalKey`, `proposal` (object with `rootKey`, `moveA`, `moveB`, `reply`), `resolvedBefore` and `resolvedAfter` (two booleans in A/B order), `published`, `updates`, `complete` and final `move`. Compute the proposal and its key before selecting the arm-specific allocation. Preserve the release's final action rules. Optional `siblings` records identical pre-work `catalogKey`, `eligible`, `bothBefore` and arm-specific `bothAfter`. Log real evaluator calls, node counts and elapsed work as additional fields. If an arm cannot finish within the available work/bank return `complete=false` with `reason` equal to `bank`, `noIndependentTarget`, `menuQuota` or `iterationQuota`. Both branches then default to the stock choice. Malformed receipts, unexpected work counts or a changed proposal stop the run. The wall-clock cutoff, if needed, preserves the ordinary supervisor's bank reserve.

## Running on a leased Sketch5 lane

Invoke the following on the approved Linux runner using its pinned affinity, memory guard, frozen Python/referee and leased cores. The work installer, its digest, the menus and updates are fixed in the follow-up protocol before outcomes. Raw invocations start a single origin and never acquire host resources.

```sh
python lab.py --audit "$audit_dir" --build "$build_dir" build \
  --work-installer "$native_installer" --installer-sha "$installer_sha" \
  --menus "$published_menus" --updates "$complete_updates"
python lab.py --audit "$audit_dir" --build "$build_dir" qualify --color white
python lab.py --audit "$audit_dir" --build "$build_dir" qualify --color black
python lab.py --audit "$audit_dir" --build "$build_dir" origin --pair 0 --color white
```

Each deterministic slot has an exclusive new directory. A partial origin requires review. `prefix.json.gz` retains the referee replay and ordinary traces for offline checking. Decision receipts bind the compared arms. Branch files retain all forced decisions, subsequent game moves, clocks, outcomes and both workers' signatures. A failed comparison cannot overwrite earlier evidence. Fixed-work twins verify two ordinary subsequent plies, identical action, seeds, banks and signatures. They are not strength games.
