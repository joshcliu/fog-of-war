# Expansion initialization: a concrete fidelity question

Source inspection found that native `EqEngine.seed_expansion` assigns a new
0/1 regret vector whenever a node is expanded. It does not check whether another
node in the same information set was previously expanded or whether that set has
already accumulated updates. Previous-regret, visit-count and value-sum fields
remain intact. Both the frozen parent and current reach/castling repair share
this method; the running screen must remain unchanged.

This differs from the stated Obscuro procedure. In Brian Hu Zhang's thesis,
§3.8.6, a new local regret minimizer is initialized only for the first expansion
in an information set. Its initial strategy chooses the highest-valued child to
avoid an artificial value drop when replacing a leaf with its children.
[Primary source, printed page 51 / PDF page 78](https://csd.cmu.edu/sites/default/files/phd-thesis/CMU-CS-25-121.pdf#page=78).

The same source explicitly describes using the last PCFR+ iterate and purifying
it for action selection. Those choices should not be conflated with the newly
identified initialization mismatch. The mismatch is established at source level;
native effects, frequency during actual searches, and playing-strength impact
remain separate questions.

The [registered native diagnostic](../benchmarks/plans/macos-misty-seed-state-diagnostic-2026-11-04-v1.json)
is implemented but unexecuted. It compares shared and distinct information sets,
both players, and initial expansion order on each frozen module. Leaf values and
non-regret state are checked separately. It waits for the live Mac screen,
independent terminal review and existing six-world diagnostic; all executions
use the compute lock. No candidate modification or games are authorized by a
diagnostic pass. Actual-search occurrence must be measured before selecting a
policy intervention, with new private cases and a fresh protocol.

Source locations: the frozen native `seed_expansion` method in
`.build/misty-macos-descendant-diagnostic-v1/source/fow_rust/src/lib.rs`, and its
unchanged counterpart in `.build/misty-macos-private-castling-v1/source/`.
The diagnostic protocol pins both source/runtime manifests. No failed study,
default, timing arm or incumbent was changed.
