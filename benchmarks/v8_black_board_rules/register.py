"""Freeze the comparison before any prospective game is observed."""
import hashlib
import json
from pathlib import Path

from benchmarks.v7_fresh_grid.register import fresh_openings

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
JOB = "sketch5-v8-black-board-rules-2026-11-25-v1"
PRIOR = "sketch5-v8-black-cover-forks-2026-11-24-v2"


def register():
    plans = ROOT/"benchmarks/plans"
    target = plans/(JOB+".json")
    if target.exists():
        raise FileExistsError(target)
    parent = json.loads((plans/(PRIOR+".json")).read_bytes())
    base = Path(parent["output"])
    files = list((ROOT/base/"sources").iterdir()) + [plans/(PRIOR+".json"), ROOT/"benchmarks/v8_black_defense/study.py"]
    remote = dict(parent["remoteHashes"], **parent["hashes"])
    remote.update({str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files})
    lines = []
    for s in range(3):
        for opening in fresh_openings(514800077+s):
            if opening not in lines:
                lines.append(opening)
    assert len(lines) >= 24
    p = {k:parent[k] for k in ("clock", "example", "frozenExperiment", "modelPython", "opponent", "release", "stockfish")}
    p.update(id=JOB, output="results/"+JOB, runner="benchmarks/v8_black_board_rules/study.py",
        resources=dict(parent["resources"], maximumWorkers=48), baseLaboratory=str(base),
        qualificationSeed=514000097, bootstrapSeed=514000099, remoteHashes=remote,
        hashes={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest()
                for f in sorted(HERE.iterdir()) if f.suffix in (".hpp", ".py")},
        origins=[dict(seed=514010077+i*4096, opening=lines[i//2] if i%2 else []) for i in range(48)],
        hypothesis="On Black moves where the v7 commitment agrees with the highest weighted mean on its actual completed search, modest protection against misweighted boards can improve terminal points.",
        intervention="Native tree, histories, opponent strategies and values fixed. Group identical full State keys, averaging their values under native reach times chance. Use only positive-mass histories matching Black's real private history. Select the move that maximizes the minimum expected value if up to 0.10 total-variation mass shifts among represented worlds. Baseline is the played v7 move. The weighted median, lowest-quarter CVaR and per-board minimax regret are shadow rules only.",
        design="48 independent seeded v7-v7 origins, 24 natural and 24 distinct new four-ply starts; 180+2. Sample Black's alternate turns from pre-move ply 7 through 69, offset balanced within start type. Require >=12 seconds after search, both seats idle, at least 8 positive distinct boards and effective sample size >=4. Fork the first strict mean/robust disagreement where the played v7 move is the mean winner. Charge elapsed readout/aggregation to Black before cloning. No condition on actual danger, true board, current score, or uncompressed belief. Non-enrolling games play to terminal. At most 96 terminal branches. No extending seeds.",
        checks="Linux arithmetic contract, default-off fixed-work parity and identical-action fork. Repeat the readout on the same completed Black tree. Reproduce v7's own expected value from the weighted board/action matrix and its strategy on every priced turn. All forks preserve the parents' private state, model, clocks and future random streams. Incomplete readouts abstain. Both branches continue ordinary v7 immediately after the single intervention.",
        analysis="Primary: paired terminal Black points on selected fresh decisions; 10,000 paired bootstrap resamples of origins, better/worse/ties, clock and replay checks, including forfeits. Require >=16 pairs, positive 95% lower bound and zero forfeits to qualify for a full Black playing candidate. Report unconditional per-origin effect as a descriptive measure and natural versus prescribed starts separately. One search-sensitivity experiment, not a full-time-strength comparison. Only v7 as opponent.")
    with target.open("x") as f:
        json.dump(p, f, indent=2)
        f.write("\n")
    print(target)


if __name__ == "__main__":
    register()
