"""Seal the 2x2 opening architecture experiment and its Linux inputs."""
import json
from pathlib import Path
from benchmarks.v7_fresh_grid import register as openings
from benchmarks.v8_opening_architecture.build import HERE, ROOT, census

JOB="sketch5-v8-opening-memory-decay-2026-11-26-v1"
PARENT="sketch5-v8-uncapped-opening-eight-2026-11-26-v1"
AFTER="sketch5-v8-before-commit-forks-2026-11-26-v2"

def register():
    parent=openings.PLANS/(PARENT+".json")
    p=json.loads(parent.read_bytes())
    for k in ("variants","timing","control","method","design","analysis","hypothesis","preflight","gate","stopping","measurement"):
        p.pop(k,None)
    lines=[]
    for seed in (977140019,977140031,977140043):
        for line in openings.fresh_openings(seed):
            if line not in lines and len(lines)<25:lines.append(line)
    assert len(lines)==25
    for f in [parent,*(f for f in sorted(HERE.iterdir()) if f.suffix in (".py",".inc",".cpp"))]:
        p["hashes"][str(f.relative_to(ROOT))]=census.wide.grid.engine.digest(f)
    p.update(id=JOB,output="results/"+JOB,runner=str((HERE/"study.py").relative_to(ROOT)),queuedAfter=AFTER,
        firstSeed=977810037,probeSeed=977720011,bootstrapSeed=977720043,openingSeed=977140019,
        openings=[o for line in lines for o in ([],line)],
        design="2x2 with control, private memory only, relevance decay only, and both. 100 games per arm against the actual frozen submitted v7 executable. The same 50 seed blocks (25 natural and 25 new four-ply openings), both seats, identical seat seeds and 180+2. Shuffle the combined roster. Candidate base is the eight-own-move census with post-commit preparation and ordinary 256-root search thereafter. The pre-commit intervention is absent in all arms.",
        memory="Carry up to 256 hypothetical trajectories from the start. Apply our recorded move, enumerate legal enemy moves with a uniform legal proposal, enforce both incoming private views and continued play including repetition, and systematically resample proportional to surviving mass. For each fresh root through turn eight, draw one legal opponent private history conditional on that exact endpoint. Native carried histories remain. On no witness retain the base synthetic identity. Native opponent information sets and the associated gadget are regrouped; the number of fresh board slots does not increase. Memory estimation time is billed to the game and deducted from the four-second opening refinement target. Forced prefix decisions retain their native fixed-work path.",
        decay="Through own turn 12 inspect expanded decisions on present and possible next private views, up to 40ms per pass inside the target. Keep branches whose leading moves are within .05 value, whose best disagrees with the shared policy, or whose top-two replies expose a fatal outcome or .25 expected-to-worst drop. Among others group by complete own private history, best action and three value bands cut at +/-.25; retain full representatives with ranks 1,4,9,... in native traversal order. Other eligible branches keep every root action but use the last backed-up value at deeper redundant boundaries; individually risky continuations stay active. Skip the corresponding CFR and expansion work. Wake every stored subtree before the next harvest. No deletion of belief boards, tree nodes or history.",
        diagnostic="Independent native contracts for two different candidate positions with the same opponent views, exact own-action histories, unmatched board fallback, payoff conservation at the instant of folding, protected terminal loss, and restoration. Linux default-off parity in both seats and matched private-prefix fixtures must pass before games. Game-strength evaluation runs even if the decay logic seldom fires. Its interpretation requires actual solver passes skipped. All game traces retained.",
        outcomes="Report arm points, colors, fallback, either-seat forfeits, total opening clock and iterations, witnessed and ambiguous assignments, folded versus actually skipped passes and next-turn restorations. On available real opponent replies compare log loss of a pre-reply frozen forecast: 32 systematic weighted private paths, .9 opponent strategy plus .1 legal uniform, uniform with missing strategy, terminal mass accounted, floor 1e-6; report coverage and zero-probability misses. Forecasts examine post-choice policies before feedback and use a separate RNG. Strength is the primary endpoint.",
        gate="Pair both seats by seed block, stratified natural versus prescribed. Report candidate-minus-control paired 95% intervals and the 2x2 interaction. For the three comparisons against control use the lower .8333 percentile for a Bonferroni-adjusted two-sided 95% family threshold. Advance only with >=60/100, a positive adjusted lower bound, measured activation of each selected feature, and no forfeits in the arm or control. Requires fresh replication. Count each failure and preserve missing observations.")
    target=openings.PLANS/(JOB+".json")
    with target.open("x") as f:json.dump(p,f,indent=2);f.write("\n")

if __name__=="__main__":register()
