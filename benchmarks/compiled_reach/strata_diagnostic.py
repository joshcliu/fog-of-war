"""Compare search-board representations on prior losing positions, without outcome labels."""
from collections import Counter
import json
from pathlib import Path
import random
from statistics import mean
import sys

from root_strata_replay import BASE, ROOT, replay
from root_strata import features, representatives
import chess


def study(enum,side):
    n=enum.size
    if n<=128:
        return dict(size=n,eligible=False)
    rng=random.Random(631117969)
    # One held-fixed uniform reference panel per position. Both compression
    # methods see exactly the same 1024-board subpool in each repetition.
    fens=enum.native.get_by_index(rng.sample(range(n),min(n,8192)))
    keys=[features(f,side) for f in fens]
    king=chess.Board(fens[0]).king(side)
    squares=list(chess.scan_forward(chess.BB_KING_ATTACKS[king] | chess.BB_SQUARES[king]))
    def vector(sample):
        return [sum(mask>=0 and bool(mask & (1<<sq)) for mask,_ in sample)/len(sample) for sq in squares]
    target=vector(keys)
    errors={"uniform":[],"stratified":[]}
    for _ in range(64):
        pool=rng.sample(keys,min(1024,n))
        indices=representatives(pool,128,rng.randrange(len(pool)))
        for name,subset in [("uniform",pool[:128]),("stratified",[pool[i] for i in indices])]:
            errors[name].append(mean(abs(actual-x) for actual,x in zip(target,vector(subset))))
    return dict(size=n,eligible=True,reference=len(keys),repetitions=64,
                meanAbsoluteFrequencyError={arm:mean(err) for arm,err in errors.items()})


if __name__=="__main__":
    records=[]
    for end in json.loads((BASE/"independent-review.json").read_text())["endings"]:
        if end["losingBot"]=="wide":
            result={}
            replay(end,lambda enum,side:result.update(study(enum,side)))
            records.append(dict(id=end["id"],**result))
    path=ROOT/"results/wide-refinement-strata-frequency-diagnostic-v1.json"
    with path.open("x") as handle:
        json.dump(records,handle,indent=2)
    print(json.dumps(records))
