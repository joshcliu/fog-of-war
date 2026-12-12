"""Fit successive whole-game private players, then qualify untouched opening families."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import numpy as np
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.fitted_search_data import PLAN, collect
from benchmarks.submission_composition.study import read,save,sha


def split(key):
    bucket=int(key,16)%10
    return "test" if bucket==0 else "validation" if bucket==1 else "train"


def ridge(x,y,w,regularization):
    features=np.asarray(x,dtype=np.float64)
    scale=np.asarray(w,dtype=np.float64)
    scale/=scale.sum()
    mean=scale @ features
    dev=features-mean
    sd=np.sqrt(np.maximum(scale@(dev*dev),1e-3))
    normalized=dev/sd
    gram=normalized.T@(scale[:,None]*normalized)
    gram.flat[::gram.shape[0]+1]+=regularization
    target=float(scale@y)
    slopes=np.linalg.solve(gram,normalized.T@(scale*(y-target)))/sd
    return slopes, target-float(mean@slopes)


def fit_value(games,p):
    x=[];y=[];weights=[]
    for _,_,reward,states,_ in games:
        if len(states):
            x.extend(states);y.extend([reward]*len(states));weights.extend([1/len(states)]*len(states))
    return ridge(x,np.asarray(y),weights,p["ridge"])


def backup(row,critic):
    weights,bias=critic
    values=np.clip(row["next"]@weights+bias,0,1)
    return np.where(np.isnan(row["endpoints"]),values,row["endpoints"])


def fit_games(games,fit,p,generation,folder):
    train=[g for g in games if split(g[1])=="train"]
    folds=[[g for g in train if (int(g[1],16)//10)%2==side] for side in range(2)]
    assert all(len({g[1] for g in fold})>=8 for fold in folds)
    critics=[fit_value(folds[1-i],p) for i in range(2)]
    final=fit_value(train,p)
    X={a:[] for a in ("backup","terminal")}
    Y={a:[] for a in X};W={a:[] for a in X}
    for _,family,reward,_,rows in train:
        for r in rows:
            x=r["x"]; k=r["selected"]
            X["backup"].extend(x);Y["backup"].extend(backup(r,critics[(int(family,16)//10)%2]))
            W["backup"].extend(np.full(len(x),1/len(x)))
            X["terminal"].append(x[k]);Y["terminal"].append(reward);W["terminal"].append(1.)
    paths={}; models={}
    for a in X:
        coef,bias=ridge(X[a],np.asarray(Y[a]),W[a],p["ridge"])
        coef[-1]+=bias  # final feature is identically one
        path=folder/f"{a}.npz";assert not path.exists()
        np.savez_compressed(path,weights=coef,seed=fit,value=final[0],valueBias=final[1])
        with np.load(path,allow_pickle=False) as f:
            assert np.array_equal(coef,f["weights"]) and np.isfinite(coef).all()
        paths[a]=str(path.relative_to(ROOT));models[a]=coef
    counts={part:dict(games=len([g for g in games if split(g[1])==part]),
                      families=len({g[1] for g in games if split(g[1])==part}))
            for part in ("train","validation","test")}
    return models,final,dict(generation=generation,fits=paths,sha256={a:sha(ROOT/f) for a,f in paths.items()},
                             counts=counts,trainingExamples={a:len(X[a]) for a in X})


def evaluate(games,models,critic,temperature):
    scores={}
    families={}
    for part in ("validation","test"):
        by_game=[]
        for _,key,reward,states,rows in games:
            if split(key)!=part or not rows:
                continue
            stats={a:[] for a in models}
            for r in rows:
                target=backup(r,critic)
                for a,w in models.items():
                    q=(r["x"]@w).clip(0,1)
                    choice=np.argmax(r["prior"]+q/temperature)
                    residual=q-target
                    stats[a].append([float(np.mean((residual-residual.mean())**2)),
                                     float(r["lost"][choice]),float((q[r["selected"]]-reward)**2)])
            by_game.append(dict(family=key,decisions=len(rows),metrics={a:np.asarray(s).sum(0).tolist() for a,s in stats.items()}))
        total=sum(r["decisions"] for r in by_game)
        scores[part]={a:(np.sum([r["metrics"][a] for r in by_game],axis=0)/total).tolist() for a in models}
        families[part]=by_game
    return scores,families


def main():
    p=read(PLAN);out=ROOT/p["output"];out.mkdir(exist_ok=False)
    paths=[Path(__file__).resolve(),PLAN,ROOT/"research/fitted_private_search.py",ROOT/"research/private_action_returns.py",
           ROOT/"research/observable_goal_player.py",ROOT/"research/full_menu_player.py",ROOT/"research/terminal_plan_player.py",
           ROOT/"benchmarks/plan_returns/fitted_search_data.py",ROOT/"benchmarks/plan_returns/fitted_search_games.py",
           ROOT/"benchmarks/plan_returns/terminal_player.py",ROOT/"benchmarks/plan_returns/terminal_selfplay.py",
           ROOT/"vendor/mit-starter/referee.py",ROOT/"vendor/mit-starter/uniform_random.py",
           *(ROOT/p[k] for k in ("encoder","defenderReturns","defenderWeights"))]
    pins={str(f.relative_to(ROOT)):sha(f) for f in paths}
    save(out/"pins.json",pins)
    records={};passed=True
    for fit in p["seeds"]:
        games=[];checkpoint=None
        for generation in range(1,p["rounds"]+1):
            data,logs=collect(fit,generation,checkpoint,out)
            games.extend(data)
            folder=out/f"{fit}-generation-{generation}"
            models,critic,record=fit_games(games,fit,p,generation,folder)
            checkpoint=ROOT/record["fits"]["backup"]
            save(folder/"fit.json",dict(**record,gameLogHashes=logs))
            print("Complete",fit,generation,record["counts"],flush=True)
        metrics,groups=evaluate(games,models,critic,p["temperature"])
        save(folder/"heldout-by-game.json",groups)
        seed_passed=True
        for split_name, arms in metrics.items():
            b,t=arms["backup"],arms["terminal"]
            seed_passed &= (record["counts"][split_name]["families"]>=8 and b[0]<t[0] and b[1]<=t[1]+.01)
        records[str(fit)]=dict(final=record,metrics=metrics,passes=bool(seed_passed))
        passed &= seed_passed
    assert all(sha(ROOT/f)==v for f,v in pins.items())
    save(out/"offline-review.json",dict(metrics=["within-menu backup error","immediate exposure","played-action terminal Brier"],
                                        byFit=records,passes=bool(passed)))
    if passed:
        from benchmarks.plan_returns.fitted_search_games import tournament
        tournament(p,out,records)
    print("Offline gate",passed,flush=True)


if __name__=="__main__":
    with compute_slot("two generations of fitted population search"):main()
