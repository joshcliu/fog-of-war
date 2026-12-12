"""Test the already-recorded switches against two different private opponent policies."""
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.checkpoint_rollouts.holdout import BASE, OUTPUT, CONFIG, MODEL, PrivateHistory
from benchmarks.checkpoint_rollouts.controller import branch
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.opponent_portfolio.policy import capture_choice,pursue
from benchmarks.opponent_portfolio.rollout_opponent import RolloutOpponent
from referee import FowBoard,position_key,observation,fow_moves


class OtherOpponent:
    def __init__(self, own, seat, style):
        self.own,self.seat,self.style=own,seat,style

    def probabilities(self,view,menu,side,ply):
        if side==self.seat:
            return self.own.probabilities(view,menu,side,ply)
        chosen=capture_choice(view,menu) if self.style=="capture" else pursue(view,side,menu)
        return {m:float(m==chosen) for m in menu}


def score(case):
    game=BASE/case["game"]/"game"
    spec,replay=read(game/"spec.json"),read(game/"replay.json")
    row=next(r for r in (json.loads(s) for s in (game/"candidate.jsonl").read_text().splitlines()) if r["ply"]==case["ply"])
    seat=case["side"]=="white"
    hist=PrivateHistory(seat)
    for f in replay["frames"][:row["ply"]+1]:
        hist.accept(f[case["side"]])
    menu={m.uci() for m in hist.legal_moves()}
    cfg=read(CONFIG)
    rng=random.Random(f"{spec['seed']}|{row['digest']}|{row['ply']}")
    roots=sorted(set(row["roots"]))
    used={position_key(FowBoard(f)) for f in rng.sample(roots,min(cfg["worlds"],len(roots)))}
    fresh={}
    for fen in roots:
        b=FowBoard(fen)
        key=position_key(b)
        if key not in used and key not in fresh and b.turn==seat and observation(b,seat)==hist.current and {m.uci() for m in fow_moves(b)}==menu:
            fresh[key]=b
    held=random.Random("fresh-roots|"+spec["id"]).sample(list(fresh.values()),4)
    actor=RolloutOpponent(MODEL)
    outcomes={}
    for style in ("capture","pressure"):
        policy=OtherOpponent(actor,seat,style)
        seeds=random.Random("separate-style-stress|"+case["game"])
        pairs=[]
        for b in held:
            for _ in range(4):
                seed=seeds.getrandbits(64)
                pairs.append([branch(b,a,policy,seed,row["ply"],128,float("inf")) for a in (case["original"],case["selected"])])
        outcomes[style]=pairs
    return dict(game=case["game"],side=case["side"],ply=case["ply"],outcomes=outcomes)


if __name__=="__main__":
    with compute_slot("opponent-style stress on RC1's frozen choices"):
        holdout=read(OUTPUT)
        changed=[r for r in holdout["cases"] if "pairs" in r and r["selected"]!=r["original"]]
        with ProcessPoolExecutor(max_workers=4) as pool:
            rows=list(pool.map(score,changed))
        summary={}
        for style in ("capture","pressure"):
            pairs=[p for r in rows for p in r["outcomes"][style]]
            summary[style]=dict(pairs=len(pairs),gainBounds=[sum(a[0]-b[1] for b,a in pairs),sum(a[1]-b[0] for b,a in pairs)],
                              censored=sum(v[0]!=v[1] for p in pairs for v in p))
        result=dict(changedDecisions=len(changed),summary=summary,cases=rows,inputSha256=sha(OUTPUT))
        save(ROOT/"results/local-paired-rollouts-rc1-opponents.json",result)
        print(json.dumps(summary))

