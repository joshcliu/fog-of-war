"""Freeze the prospective test and separate its historical illustration."""
from pathlib import Path
import hashlib
import json
from benchmarks.v7_fresh_grid.register import fresh_openings

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
JOB="sketch5-v8-quiet-defense-2026-11-24-v1"
PARENT="sketch5-v8-black-cover-forks-2026-11-24-v2"
PLAN=ROOT/"benchmarks/plans"/(JOB+".json")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if PLAN.exists():
        raise FileExistsError(PLAN)
    prior_path=ROOT/"benchmarks/plans"/(PARENT+".json")
    p=json.loads(prior_path.read_bytes())
    base=Path(p["output"])
    pawn=Path("results/sketch5-v7-overnight-field-2026-11-24-v3/replicate/v7-4261400057-score-black")
    remote=dict(p["remoteHashes"])
    for f in [*sorted((ROOT/base/"sources").iterdir()), ROOT/pawn/"replay.json.gz",ROOT/pawn/"black.jsonl.gz",
              prior_path,ROOT/"benchmarks/v8_black_defense/build.py",ROOT/"benchmarks/v8_black_defense/study.py"]:
        remote[str(f.relative_to(ROOT))]=sha(f)
    lines=[]
    for offset in range(9):
        for line in fresh_openings(495820003+offset):
            if line not in lines: lines.append(line)
    assert len(lines)>=96
    origins=[dict(seed=495010001+i*4096,opening=lines[i//2] if i%2 else []) for i in range(192)]
    p.pop("amendment",None)
    p.update(id=JOB,runner="benchmarks/v8_quiet_defense/study.py",output="results/"+JOB,
             baseLaboratory=str(base),pawnReplay=str(pawn/"replay.json.gz"),pawnTrace=str(pawn/"black.jsonl.gz"),
             qualificationSeed=495009001,illustrationSeed=495009003,bootstrapSeed=495009005,origins=origins,
             hashes={str(f.relative_to(ROOT)):sha(f) for f in HERE.iterdir() if f.suffix in (".py",".hpp",".cpp")},
             remoteHashes=remote,resources=dict(p["resources"],maximumWorkers=48),
             design="192 fresh v7-v7 origins, alternating 96 natural starts and 96 distinct prescribed four-ply openings. Both native actors use the submitted v7 search configuration and time control. First qualifying Black decision after ply 4, any game phase, at least 12 seconds after ordinary search and both seats quiescent. Exhaust all 192 origins once. One matched continuation per enrolled origin. Development game is excluded.",
             intervention="Consider complete, never-compressed Black beliefs of 2 to 1024 boards. Count all worlds where v7 exposes its king. Require mixed risk and a single hidden White piece (same kind and square before our move) attacking the resulting king on >=2 boards and >=10% of this entire belief. Test every legal move. A quiet defense survives on all boards, never captures or promotes or directly attacks the White king. Rank covers on up to 8 sampled safe worlds, then compare up to 3 leaders and native after one private-view-conditioned best White reply using up to 4 risky worlds plus the same safe worlds, preserving stratum frequency. Force highest-scoring quiet cover only when its estimated total value is strictly LOWER than native. Probe RNG and evaluator independent. One second including geometry; incomplete probes abstain. Charge the clock for actual elapsed probe work in both branches; after the one override both seats continue ordinary v7. Count ongoing-game probe time even if no switch.",
             checks="Linux replay of all 54 private Black turn counts from the development history. Require 25/69 worlds with the same hidden pawn on f3, four universally safe quiet moves, a lower-rated selected defense and zero immediate exposures for it. Fixed-work parity vs frozen v7 and identical-action clone contract on the older short illustration. Separately play historical Ke4 and the contract-selected quiet move with reconstructed v7 trees and archived clocks; label development result. All prospective forks match living trees, models, clocks and future RNG at split. No referee truth in selection.",
             analysis="Primary statistic is the paired difference in terminal Black points over enrolled fresh origins, 95% paired opening bootstrap. Report wins saved and lost, draws, time forfeits, audit every legal turn, real immediate exposures after selection, natural and prescribed starts, and strata split by common hidden attacker support [10,25)% or >=25%. Conditional fork result only. Require >=16 pairs, strictly positive lower bound and zero forfeits before testing a full Black candidate. Never extend a sparse or unpromising run using its old seeds. Report development separately; preserve any failed fixture or infrastructure stop.")
    reviewer="benchmarks/v8_black_defense/review.py"
    p["hashes"][reviewer]=sha(ROOT/reviewer)
    with PLAN.open("x") as f:
        json.dump(p,f,indent=2)
        f.write("\n")
    print(PLAN)


if __name__=="__main__":
    main()
