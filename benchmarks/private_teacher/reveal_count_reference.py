"""Train a smoothed sighting table on training families and score validation reveals."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.private_teacher.fit_study import read, sha, write
from benchmarks.private_teacher.reveals import CLASSES, examples, probability
from benchmarks.compute_slot import compute_slot
import math


def run(plan):
    collection = ROOT / plan['collection']
    specs = read(collection / 'protocol.json')['games']
    total, cells, history = Counter(), defaultdict(Counter), defaultdict(Counter)
    result = {}
    for split in ('train','validation'):
        sums, rows = Counter(), Counter()
        for s in specs:
            if s['split'] != split:
                continue
            folder = collection / f"game-{s['index']:04d}"
            for side in ('white', 'black'):
                if s['opponent']!='selfplay' and (side=='white')!=s['teacherWhite']:
                    continue
                path = folder / (side+'-private.json')
                assert sha(path) == plan['hashes'][str(path.relative_to(ROOT))]
                for cell, last, label, _ in examples(read(path),rows):
                    if split=='train':
                        total[label]+=1
                        cells[cell][label]+=1
                        history[cell,last][label]+=1
                    else:
                        base=probability(total,label,1/len(CLASSES),len(CLASSES))
                        by_square=probability(cells[cell],label,base,16)
                        specific=probability(history[cell,last],label,by_square,16)
                        sums.update(dict(reveals=1, revealLoss=-math.log(specific),
                                         enemyReveals=int(label in 'pnbrqk'),
                                         enemyLoss=-math.log(specific) if label in 'pnbrqk' else 0.))
        result[split]=dict(counts=rows, metrics=sums)
    return result

if __name__=='__main__':
    with compute_slot('private-reveal-sighting-reference'):
        write(Path(sys.argv[2]),run(read(Path(sys.argv[1]))))
