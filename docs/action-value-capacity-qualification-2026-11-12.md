# Capacity-aware collector qualification

This study repairs a collection contract, not the playing bot. The failed V1
corpus remains failed and excluded from model fitting. It stopped after 562
attempts: 561 clean sources, one failure, 206 unstarted. No continuations ran.

Two exact diagnostic replays matched the preceding private history and reproduced
the failure. At ply 31, Black had 14,943 compatible worlds, returned legal c8e6
from its retained 96-iteration policy, and had no evaluator stop or restart.
The live tree contained 7,958 nodes. A possible 256-child expansion would exceed
the existing 8,192-node limit, so the runtime raised `bounded tree capacity` and
returned its completed policy. It took about 0.54 seconds of a 20-second allowance.
The collector incorrectly demanded 128 iterations and no interruption.

The original parent-512 target was **56**, not 48 as incorrectly written in the
earlier frozen diagnostic description. This qualification deliberately targets
ply **31**, so it tests restoring immediately after the actual capacity stop.

## Isolated change

The new actor records the original exception message and phase without changing
exception flow, RNG, native tree cap, policy, timing, or production defaults.
It saves the returned decision before admission checks. Ordinary searches must
still complete all 128 iterations. A capacity endpoint is admitted only with:

- Exactly one capacity exception during search, no other interruption.
- A completed retained policy with 1–127 iterations and nonempty belief.
- An actual tree at or below 8,192 nodes whose next 256-child expansion could
  exceed the limit; the saved policy's tree cannot exceed the actual tree.
- Complete private enumeration, legal move, no error or optional guard, no
  unfinished evaluator query, stop, drain, restart or kill.
- The same 20-second diagnostic allowance, within 150 ms accounting tolerance.

The strict upper bound follows the solver order: expansion occurs before the
iteration counter/checkpoint; the function returns after the last iteration.
No time-limit endpoint or partial evaluator operation becomes training data.
The qualified unclocked belief updates and all other actor behavior are unchanged.

## Registered cases, resources and stopping rule

One consumed development case uses seeds 98315121/98315122 and target ply 31.
Only the repaired collector runs it. Require exact prior private decisions,
the known c8e6/96-iteration capacity endpoint, and **two exact restored follow-ups**
with both players' private controllers and completed evaluator histories cloned.
This is fault reproduction, never a replacement or held-out strength observation.

Eight fresh cases use seed pairs 98610001+10i / 98610002+10i for i=0..7 and targets
24,25,40,41,56,57,64,65. Run each once through the frozen and repaired collectors.
Require identical private states, moves, actual policy, historical readouts,
RNG, and evaluator-query histories for every ordinary decision. Require at least
eight restored follow-ups across fresh workers. Unexpected frozen failures,
capacity stops in fresh cases, audit failures or provenance changes fail this
qualification; no replacements, retries or relaxation after viewing outcomes.

There are 17 source workers on at most 16 disjoint two-core/SMT CPU lanes, two
startup slots, 8 GiB RSS per worker, 160 GiB aggregate watchdog, 600 seconds per
worker and 1,800 seconds for the study. GPUs are unnecessary. All workers are
owned by one source/compute-locked parent. The official referee verifies actions
and views afterward; actors receive private observations and their own state only.

A pass permits separately registering a fresh corpus with explicit bounded-work
semantics. It does not resume V1, train a model, launch strength games, alter a
default or authorize an arena upload. Preserve every attempt and failure.
