"""Fit and evaluate a two-parameter fog game-point calibration with seed-cluster intervals."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot

HERE=Path(__file__).parent
BASE=ROOT/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
ENGINE=ROOT/"reference/assets/stockfish14"
TRAIN=("entry-chance","common-action","king-horizon","opponent-response","opportunity-spread","survival-exchange")
TEST=("covered-solve","sibling-scores-matches","misty-issues-8-16")
OUT=ROOT/"results/local-v6-score-calibration-2026-11-21-v1"

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,data):
    with p.open("x") as f:json.dump(data,f,indent=2,allow_nan=False)

def collect(cohorts,exe):
    games=[];packets=[];rows=[];pins={}
    for cohort in cohorts:
        folder=ROOT/("results/sketch5-v6-"+cohort+"-2026-11-21-v1/match")
        games_in_cohort=sorted(folder.glob("control-*/score.json"));assert len(games_in_cohort)==50
        for scorefile in games_in_cohort:
            meta=json.loads(scorefile.read_bytes());path=scorefile.with_name("replay.json.gz")
            pins[str(path.relative_to(ROOT))]=sha(path)
            with gzip.open(path,"rt") as f:game=json.load(f)
            y={"1-0":1.,"1/2-1/2":.5,"0-1":0.}[game["result"]]
            assert meta["arm"]=="control" and meta["points"]==(y if meta["color"]=="white" else 1-y)
            board=referee.FowBoard();chosen=0
            for ply,frame in enumerate(game["frames"][1:],1):
                move=frame["move"]
                if ply>=8 and (ply-8)%7==0 and ply<len(game["frames"])-1:
                    packets.append(board.fen(en_passant="fen",promoted=True)+"\t"+move)
                    rows.append(dict(game=len(games),ply=ply,y=y));chosen+=1
                board.push_uci(move)
                assert frame["white"]==referee.observation(board,True) and frame["black"]==referee.observation(board,False)
            games.append(dict(cohort=cohort,id=meta["id"],seed=meta["seed"],points=y,n=chosen,forfeit=game.get("failedSide")))
    result=subprocess.run([exe,ENGINE],input="\n".join(packets)+"\n",text=True,capture_output=True,check=True)
    for row,line in zip(rows,result.stdout.splitlines(),strict=True):
        row["u"]=float(line);assert -1<=row["u"]<=1
    return dict(games=games,rows=rows,hashes=pins)

def arrays(dataset):
    u=np.array([r["u"] for r in dataset["rows"]]);y=np.array([r["y"] for r in dataset["rows"]])
    w=np.array([1/dataset["games"][r["game"]]["n"] for r in dataset["rows"]])
    return u,y,w
def shaped(u,s):
    z=np.tanh(s*np.arctanh(np.clip(u,-1+1.e-12,1-1.e-12)))
    return np.where(abs(u)==1,u,z)
def fit(d):
    u,y,w=arrays(d)
    def eval_s(s):
        z=shaped(u,s);a=np.clip(np.sum(w*z*(2*y-1))/np.sum(w*z*z),.5,1.)
        return float(np.average(((1+a*z)/2-y)**2,weights=w)),float(a)
    grid=np.linspace(.4,2.5,101);i=min(range(len(grid)),key=lambda j:eval_s(grid[j])[0])
    lo=grid[max(0,i-1)];hi=grid[min(100,i+1)]
    for _ in range(50):
        a,b=lo+(hi-lo)/3,hi-(hi-lo)/3
        if eval_s(a)[0]<eval_s(b)[0]:hi=b
        else:lo=a
    best=min([.4,(lo+hi)/2,2.5,1.],key=lambda s:eval_s(s)[0])
    return dict(s=float(best),q=float((1-eval_s(best)[1])/2))

def test(d,model):
    u,y,w=arrays(d)
    pred=(1+(1-2*model["q"])*shaped(u,model["s"]))/2
    old=(1+u)/2;delta=(old-y)**2-(pred-y)**2
    game_ids=np.array([r["game"] for r in d["rows"]])
    gains=np.bincount(game_ids,weights=w*delta,minlength=len(d["games"]))
    seeds={};cohorts={}
    for g,score in zip(d["games"],gains,strict=True):
        if g["n"]:
            seeds.setdefault((g["cohort"],g["seed"]),[]).append(score)
            cohorts.setdefault(g["cohort"],[]).append(score)
    # Ratio of summed game differences to number of sampled games, even with short games.
    stats=np.array([(sum(v),len(v)) for v in seeds.values()]);rng=np.random.default_rng(17985601)
    s=stats[rng.integers(len(stats),size=(8192,len(stats)))].sum(axis=1)
    conf=np.maximum(old,1-old);fav=np.where(old>=.5,y,1-y);bins=[]
    for a,b in ((.5,.7),(.7,.85),(.85,.95),(.95,.99),(.99,1.01)):
        mask=(conf>=a)&(conf<b)
        if mask.any():
            bins.append(dict(low=a,high=min(b,1.),positions=int(mask.sum()),games=len(set(game_ids[mask])),
                             baseline=float(np.average(conf[mask],weights=w[mask])),actual=float(np.average(fav[mask],weights=w[mask]))))
    effect=float(np.average(delta,weights=w));lo,hi=map(float,np.quantile(s[:,0]/s[:,1],[.025,.975]))
    return dict(positions=len(u),games=sum(g["n"]>0 for g in d["games"]),seeds=len(seeds),forfeits=sum(bool(g["forfeit"]) for g in d["games"]),
                baseline=float(np.average((old-y)**2,weights=w)),fitted=float(np.average((pred-y)**2,weights=w)),gain=effect,
                interval=[lo,hi],qualified=effect>=.003 and lo>0,bins=bins,byCohort={k:float(np.mean(v)) for k,v in cohorts.items()})

if __name__=="__main__":
    with compute_slot("v6-ordinary-leaf-confidence"):
        OUT.mkdir(exist_ok=False);exe=OUT/"extract"
        pins={str(p.relative_to(ROOT)):sha(p) for p in [HERE/"extract.cpp",HERE/"design.md",Path(__file__),ENGINE,*BASE.glob("*")] if p.is_file()}
        save(OUT/"sources.json",pins)
        subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",BASE,HERE/"extract.cpp","-o",exe],check=True)
        train=collect(TRAIN,exe);save(OUT/"training.json",train)
        model=fit(train);save(OUT/"model.json",model)
        testset=collect(TEST,exe);save(OUT/"heldout.json",testset)
        assert {g["seed"] for g in train["games"]}.isdisjoint({g["seed"] for g in testset["games"]})
        save(OUT/"summary.json",test(testset,model))
