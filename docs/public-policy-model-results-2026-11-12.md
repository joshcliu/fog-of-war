# Public policy comparison: useful signal, failed admission gate

All six fixed fits completed on two Sketch5 GPUs in 230.24 seconds including
contracts, evaluation and independent weight replay. Integrity passed; the
preregistered prediction gate failed on top-three coverage. CPU latency passed.
No model enters a playing bot, and no game, default change or upload follows.

Current was locked before test inference. Memory improved selected validation
log loss by only 1.59% and 0.34%, below the 5% requirement in both seeds. The
locked Current models reduced test log loss by 17.06% and 17.31% versus their
corresponding learned Linear baselines. Both paired group intervals exclude
zero; the post-opening reductions were 12.12% and 12.68%. All sufficiently large
side/teacher/phase slices improved over Linear. These parts of the gate passed.

| Model | Seed | Test log loss | Top-one | Top-three |
|---|---:|---:|---:|---:|
| Linear | 95110001 | 3.0730 | 19.20% | 33.56% |
| Linear | 95110002 | 3.0714 | 19.27% | 33.60% |
| Current | 95110001 | 2.5488 | 30.64% | 50.90% |
| Current | 95110002 | 2.5396 | 31.03% | 51.04% |
| Memory | 95110001 | 2.5047 | 31.64% | 51.92% |
| Memory | 95110002 | 2.5354 | 30.28% | 51.40% |

After ply 24, Current top-three coverage fell to 44.55%/45.17%. The protocol
required 60% overall and after the opening. This failure is retained; the two
diagnostic Memory models cannot replace the locked choice after seeing test
scores. The held-out split is now consumed and may not be used for tuning.

One-thread full private encoding plus inference took 1.01/1.04 ms p95 for one
query, and 19.03/21.74 ms for a batch of 32. Those are the declared workloads;
they do not establish a 50ms budget for 256 views or arena hardware equivalence.
Current has 40,937 parameters; Memory 42,953. Peak aggregate process RSS was
about 4.72 GiB; neither GPU worker exceeded 95 MiB of PyTorch allocated memory
(this excludes driver/context allocations). All 240 checkpoints are preserved.

The server reviewer replayed all six selected weight files with a different
inference batch size and reproduced saved test probabilities. The independent
fetched review rechecked every exported row, all 240 validation selections,
group metrics, paired bootstrap intervals, legal probability support and
latency arithmetic. Nineteen source pins and 805 fetched input pins matched;
all 825 remote input/runtime hashes were unchanged. Synthetic CPU/CUDA maximum
gradient discrepancy was 1.20e-7. No infrastructure or numerical failure occurred.

## What this changes

Public expert actions carry a learnable signal beyond capture/promotion and
coordinate descriptors. Stale sightings added little for these fixed small
models. This comparison does not show that memory generally lacks value, nor
that either model can play strongly. The weak concentration after the opening
argues against limiting search to a few predicted actions.

A posthoc rank census, explicitly outside acceptance, found Current's top eight
contained the teacher action on only 65.69%/66.09% of post-opening decisions;
top sixteen reached 82.29%/83.57%. Do not turn those counts into a new passing
threshold. They suggest testing a full-support exploration distribution, if
the frozen model is used in a separately declared role at all.

Six high-confidence disagreements were inspected from private observations:

- `r4xmmrg4`, Black ply39: teacher Kxd7, network Nxd7; both capture the same
  visible knight. A mismatch alone does not identify a bad move.
- `2yfs5z1m`, Black ply121: teacher Bxd3 captures a knight; network strongly
  prefers promoting b2–b1=Q.
- `pckpqna7`, Black ply25: teacher Bxc3, network Nxe5; competing visible captures.
- `dscy73os`, Black ply25: teacher Rad7, network Bxd6.
- `z9x393p7`, White ply76: teacher Qd3, network Qxc5.
- `patsniib`, Black ply33: teacher Rde8, network Rxd3.

The latter cases show strong preferences for immediate captures over the
teacher's quieter choices. A separate referee-only post-decision check found
that none of either action's twelve resulting positions immediately exposed
the acting king. It did not simulate later play or prove either alternative
better. Observed game outcomes belong to the teacher's trajectory, not the
network's unplayed counterfactual. This is why imitation accuracy alone is
insufficient to judge playing quality.

The next question is whether a frozen weak prior can allocate some exploration
while retaining every legal action and the search's objective. That requires
a new role-specific diagnostic on fresh private decision histories, a matched
uniform exploration control, and eventual fresh games. It is not a retrospective
pass of V1, and no such integration is implemented or admitted here.

Evidence:

- Plan: `benchmarks/plans/sketch5-public-policy-model-2026-11-12-v1.json`.
- Results/checkpoints: `results/sketch5-public-policy-model-2026-11-12-v1`.
- Fetched audit: `results/public-policy-model-review-2026-11-12-v1.json`.
- Postmortem: `results/public-policy-model-postmortem-2026-11-12-v1.json`.
- Counterfactual check: `results/public-policy-model-counterfactual-audit-2026-11-12-v1.json`.
