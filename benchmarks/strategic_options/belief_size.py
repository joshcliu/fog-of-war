"""Describe coverage separately when the sampled roots cover all and a fraction of the belief."""
from collections import defaultdict
from pathlib import Path
from statistics import mean,median
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.register import write_new
from benchmarks.submission_composition.study import read


def main():
    out=ROOT/'results/local-private-check-forecast-2026-11-17-v1'
    groups=defaultdict(list)
    for g in read(out/'closed-positions.json'):
        turns={r['ply']:r for r in g['turns']}
        for row in map(json.loads,(ROOT/g['folder']/'candidate.jsonl').read_text().splitlines()):
            r=turns.get(row['ply'])
            if r is None:continue
            n=row['currentWorlds'];k=len(set(row['roots']))
            group='up to 32' if n<=32 else '33 to 4095' if n<4096 else '4096 to 79999' if n<80000 else '80000 and up'
            groups[group].append((g['seed'],n,k,r))
    summary={}
    for key,rows in groups.items():
        scores=defaultdict(list)
        for seed,n,k,r in rows:scores[seed].append(r['brier'][0]-r['brier'][1])
        summary[key]=dict(positions=len(rows),uniqueSeeds=len(scores),medianCurrentBoards=median(n for _,n,_,_ in rows),
                          medianUniqueRoots=median(k for _,_,k,_ in rows),allBoardsInSearch=sum(k==n for _,n,k,_ in rows),
                          absentEnemyKing=sum(r['absentKing'] for _,_,_,r in rows),
                          seedMeanBrierGain=mean(mean(values) for values in scores.values()))
    write_new(out/'by-belief-size.json',dict(groups=summary,
              scope='Descriptive breakdown of the already sealed ambiguous-check panel. Seed-equal within stratum. Searched positions from these archived controls; subgroup comparisons are not causal.'))
    print(summary)


if __name__=='__main__':
    with compute_slot('describe known and missing opponent king support by size of the private belief'):
        main()
