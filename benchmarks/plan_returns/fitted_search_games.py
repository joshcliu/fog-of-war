"""Fresh head-to-head controls after the fitted-search player's offline qualification."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from referee import run_match
from benchmarks.plan_returns.fitted_search_data import PLAN, assets, play
from benchmarks.plan_returns.terminal_selfplay import audited_scores
from benchmarks.submission_composition.study import read,save,sha
from research.fitted_private_search import FittedSeat


def play_group(job):
    fit,mode,rival,checkpoint,out=job
    p=assets()[0]
    path=out/f"eval-{fit}-{mode}-{rival}.jsonl"
    with path.open("x") as stream:
        for pair in range(p["evaluationPairs"]):
            base=p["evaluationSeed"]+10000*p["seeds"].index(fit)+8*pair+4*int(rival=="factored")
            for white in (False,True):
                game,_,_=play(fit,base+int(white),base+int(white)+2,rival,white,checkpoint,None)
                stream.write(json.dumps(dict(**game,pair=pair))+"\n")
    scores,details=audited_scores(path)
    return dict(file=path.name,points=sum(scores.values()),games=len(scores),**details)


def wire(fit,checkpoint,seed):
    p,encoder,*_=assets()
    assert sys.stdin.readline().strip()=="fow"
    color,base,inc=sys.stdin.readline().split()
    assert color in ("w","b") and float(base)>0 and float(inc)>=0
    seat=FittedSeat(color=="w",encoder,seed,fit,p,checkpoint)
    print("ready",flush=True)
    for line in sys.stdin:
        text=line.strip()
        if text in ("quit",""):
            return
        if len(text)==64 and set(text)<=set("?-PNBRQKpnbrqk"):
            seat.history.observe(text)
        else:
            assert float(text)>0
            move,_=seat.choose();seat.history.tracker.record_move(move)
            print("move "+move.uci(),flush=True)


def tournament(p,out,records):
    jobs=[]
    for fit in p["seeds"]:
        receipt=records[str(fit)]["final"]
        for arm in ("backup","terminal","prior"):
            checkpoint=None if arm=="prior" else ROOT/receipt["fits"][arm]
            if checkpoint:
                assert sha(checkpoint)==receipt["sha256"][arm]
            for opp in ("reward","factored"):
                jobs.append((fit,arm,opp,checkpoint,out))
    with ProcessPoolExecutor(4) as pool:
        results=list(pool.map(play_group,jobs))
    panels={};pairs={}
    for job,row in zip(jobs,results,strict=True):
        fit,arm,opp,_,_=job
        scores,_=audited_scores(out/row["file"])
        pairs[fit,arm,opp]=np.array([(scores[i,True]+scores[i,False])/2 for i in range(p["evaluationPairs"])])
        panels[f"{fit}-{arm}-{opp}"]=row
    fit=p["seeds"][0]
    with (out/f"eval-{fit}-backup-reward.jsonl").open() as stream:
        for _ in range(2):
            row=json.loads(next(stream))
            cand=[sys.executable,"-B",str(Path(__file__).resolve()),"--fit",str(fit),"--checkpoint",
                  str(ROOT/records[str(fit)]["final"]["fits"]["backup"]),"--seed",str(row["seeds"][0])]
            defender=[sys.executable,"-B",str(ROOT/"benchmarks/plan_returns/terminal_player.py"),"--encoder",
                      str(ROOT/p["encoder"]),"--checkpoint",str(ROOT/p["defenderWeights"]),"--seed",str(row["seeds"][1])]
            white,black=(cand,defender) if row["white"] else (defender,cand)
            result=run_match(white,black,base=180,increment=2,max_plies=800)
            save(out/f"wire-{row['white']}.json",result)
            assert not result.get("failedSide") and result["result"]==row["result"]
            assert [f["move"] for f in result["frames"][1:]]==row["moves"]
    passed=True;deltas=[]
    for fit in p["seeds"]:
        for opp in ("reward","factored"):
            actual=pairs[fit,"backup",opp]
            gain=actual-pairs[fit,"terminal",opp]
            passed &= gain.mean()>0 and actual.mean()>pairs[fit,"prior",opp].mean()
            if fit==p["seeds"][0]:
                passed &= actual.mean()>=.5
            deltas.append(gain)
    rng=np.random.default_rng(p["evaluationSeed"]+100)
    draws=np.mean([d[rng.integers(len(d),size=(10000,len(d)))].mean(1) for d in deltas],axis=0)
    ci=np.quantile(draws,[.025,.975])
    save(out/"game-review.json",dict(panels=panels,completed=sum(r["games"] for r in results),forfeits=0,
         backupMinusTerminal=float(np.mean(deltas)),paired95=ci.tolist(),qualifiesNative=bool(passed and ci[0]>0)))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--fit",type=int,required=True);ap.add_argument("--seed",type=int,required=True)
    ap.add_argument("--checkpoint",type=Path,required=True)
    args=ap.parse_args();wire(args.fit,args.checkpoint,args.seed)
