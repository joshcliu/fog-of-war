"""Learn enemy king transition frequencies and validate the private filter on real games."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import sys

import chess
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.private_danger.controller import decide
from benchmarks.private_danger.king_filter import KingFilter,phase
from benchmarks.private_danger.predict import Sightings,select
from benchmarks.submission_composition.study import read,save,sha

PUBLIC=ROOT/"data/public-top20-2026-11-13-v3"
OUT=ROOT/"results/private-enemy-king-filter-v1"
PLAN=ROOT/"benchmarks/plans/private-enemy-king-filter-v1.json"


def public_counts(item):
    row,teams=item
    assert all(row[s+"PlayerId"] in teams and row[s+"Version"]==teams[row[s+"PlayerId"]] for s in ("white","black"))
    path=ROOT/row["path"]
    assert row["sha256"]==sha(path)
    g=read(path)
    assert all(row[k]==g[k] for k in ("id","whitePlayerId","whiteVersion","blackPlayerId","blackVersion","rulesVersion"))
    frames=g["frames"]
    history=[]
    counts=np.zeros((3,3),dtype=int)
    for i,(f,nxt) in enumerate(zip(frames,frames[1:])):
        assert (f["ply"],nxt["ply"])==(i,i+1)
        symbol="k" if i%2 else "K"
        a,b=f["board"].index(symbol),nxt["board"].index(symbol)
        uci=nxt["move"]
        history.append(uci)
        if a==b:
            kind=0
        else:
            assert uci[:4]==chess.square_name(a)+chess.square_name(b)
            kind=1 if chess.square_distance(a,b)==1 else 2
            if kind==2:
                assert a in (4,60) and abs(a-b)==2
        counts[phase(i),kind]+=1
    return hashlib.sha256(" ".join(history).encode()).hexdigest(),counts


def train():
    p=read(PUBLIC/"plan.json")
    m=read(PUBLIC/"manifest.json")
    assert p["bothTop20"] and m["bothTop20"] and m["activeVersionsOnly"] and not m["privateLogsDownloaded"]
    teams={r["id"]:r["activeVersion"] for r in p["teams"] if r["rank"]<=20}
    assert len(teams)==20 and sha(PUBLIC/"plan.json")==m["planSha256"] and sha(PUBLIC/"leaderboard.json")==p["leaderboardSha256"]
    seen=set()
    counts=np.zeros((3,3),dtype=int)
    jobs=[(r,teams) for r in m["games"]]
    with ProcessPoolExecutor(10) as pool:
        for token,c in pool.map(public_counts,jobs,chunksize=12):
            if token not in seen:
                counts+=c
                seen.add(token)
    rates=(counts+1)/(counts+1).sum(axis=1)[:,None]
    save(OUT/"model.json",dict(counts=counts.tolist(),rates=rates.tolist(),uniqueGames=len(seen),
         publicGames=len(jobs),manifest=sha(PUBLIC/"manifest.json"),protocol=sha(PLAN),
         filter=sha(Path(__file__).with_name("king_filter.py"))))
    return rates.tolist()


def square_error(mass,sq):
    return 1.+sum(p*p for p in mass.values())-2.*mass.get(sq,0.)


def evaluate_game(job):
    study, spec, rates, model=job
    folder=ROOT/"results"/study/spec["id"]/"game"
    assert read(folder/"audit.json")["passed"] and not read(folder/"summary.json")["failure"]
    frames=read(folder/"replay.json")["frames"]
    rows={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    white=spec["color"]=="white"
    trained=KingFilter(white,rates)
    neutral=KingFilter(white)
    memory=Sightings(white)
    measures=Counter()
    sums=Counter()
    events=[]
    board=FowBoard()
    for i,f in enumerate(frames):
        view=f[spec["color"]]
        assert observation(board,white)==view
        for actor in (trained,neutral,memory):
            actor.accept(view)
        r=rows.get(i)
        enemy=board.king(not white)  # post-prediction label only
        assert enemy in neutral.mass and enemy in trained.mass
        assert abs(sum(trained.mass.values())-1.)<1e-9 and abs(sum(neutral.mass.values())-1.)<1e-9
        measures["validatedViews"]+=1
        if r:
            if (r["source"]=="search" and r["roots"] and r.get("snapshot") and
                   (r["endpoint"],r["digest"])==(r["snapshot"]["endpoint"],r["snapshot"]["digest"])):
                roots=Counter()
                for fen in r["roots"]:
                    rep=FowBoard(fen)
                    if rep.turn==white and observation(rep,white)==view:
                        roots[rep.king(not white)]+=1
                if roots and view[enemy]=="?":
                    n=sum(roots.values())
                    raw={s:c/n for s,c in roots.items()}
                    for name,p in (("native",raw),("neutral",neutral.mass),("learned",trained.mass)):
                        sums[name]+=square_error(p,enemy)
                        measures["contains_"+name]+=p.get(enemy,0.)>0
                    measures["hiddenRootTurns"]+=1
            if view[enemy]=="?":
                measures["allHiddenTurns"]+=1
                sums["everyHiddenLearned"]+=square_error(trained.mass,enemy)
            note=decide(model,memory,r)
            if note:
                moves=note["moves"]
                predictions=note["predicted"]
                raw=note["raw"]
                values=[r["kingGuard"]["values"][m] for m in moves]
                signed=[trained.adjacent_risk(m) for m in moves]
                scores=[max(p,q) for p,q in zip(predictions,signed,strict=True)]
                i0=moves.index(note["selection"])
                i1=select(moves,scores,raw,values)
                inn=select(moves,raw,raw,values)
                measures["shortlistMoves"]+=len(moves)
                losses=[]
                for idx,m in enumerate(moves):
                    board.push_uci(m)
                    king=board.king(white)
                    direct=chess.square_distance(king,enemy)==1
                    lost=board.is_attacked_by(not white,king)
                    losses.append(lost)
                    board.pop()
                    sums["adjacencyBrier"]+=(signed[idx]-int(direct))**2
                for name,ix in (("corrected",i1),("nativeSelector",inn),("historySelector",i0)):
                    measures[name+"Saved"]+=int(losses[0] and not losses[ix])
                    measures[name+"Introduced"]+=int(not losses[0] and losses[ix])
                if i0!=i1:
                    measures["changed"]+=1
                    gain=int(losses[i0])-int(losses[i1])
                    measures["gain"]+=gain
                    if gain:
                        events.append(dict(ply=i,history=moves[i0],corrected=moves[i1],delta=gain,
                             adjacency=[signed[i0],signed[i1]],historyRisk=[predictions[i0],predictions[i1]]))
        if i+1<len(frames):
            board.push_uci(frames[i+1]["move"])
    return dict(id=spec["id"],opponent=spec["opponent"],seed=spec["seed"],color=spec["color"],
         measures=measures,sums=sums,events=events)


def cohort(study,rates,model):
    plan=read(ROOT/"results"/study/"protocol.json")
    jobs=[(study,g,rates,model) for g in plan["games"] if g["stage"]=="population"]
    with ProcessPoolExecutor(10) as pool:
        cases=list(pool.map(evaluate_game,jobs,chunksize=1))
    counts=Counter()
    sums=Counter()
    groups=defaultdict(dict)
    for g in cases:
        counts.update(g["measures"])
        sums.update(g["sums"])
        assert g["measures"]["hiddenRootTurns"]>0
        groups[g["opponent"],g["seed"]][g["color"]]=g
    names=["native","neutral","learned"]
    means={n:np.mean([g["sums"][n]/g["measures"]["hiddenRootTurns"] for g in cases]) for n in names}
    by_op=defaultdict(list)
    for (op,seed),pair in groups.items():
        assert set(pair)=={"white","black"}
        by_op[op].append(np.mean([(g["sums"]["native"]-g["sums"]["learned"])/g["measures"]["hiddenRootTurns"]
                                  for g in pair.values()]))
    rng=np.random.default_rng(114360001)
    samples=np.zeros(5000)
    for v in by_op.values():
        samples+=rng.choice(v,size=(5000,len(v))).sum(axis=1)/len(groups)
    interval=np.quantile(samples,[.025,.975]).tolist()
    gain={op:sum(g["measures"].get("gain",0) for g in cases if g["opponent"]==op) for op in by_op}
    passed=means["learned"]<min(means["native"],means["neutral"]) and interval[0]>0 and sum(gain.values())>0 and min(gain.values())>=0
    report=dict(games=len(cases),means=means,paired95NativeMinusLearned=interval,gainByOpponent=gain,counts=counts,
                allHiddenBrier=sums["everyHiddenLearned"]/counts["allHiddenTurns"],
                actionAdjacencyBrier=sums["adjacencyBrier"]/counts["shortlistMoves"],passed=bool(passed),cases=cases)
    return report


if __name__=="__main__":
    with compute_slot("fit and evaluate isolated private enemy king filter"):
        OUT.mkdir(exist_ok=False)
        rates=train()
        predictor=read(ROOT/"results/private-history-action-danger-v1/model.json")["history"]
        for stage,study in (("development","sketch5-private-danger-origins-2026-11-14-v1"),
                            ("evaluation","sketch5-paired-rollouts-2026-11-14-rc2")):
            report=cohort(study,rates,predictor)
            save(OUT/(stage+".json"),report)
            print(json.dumps({k:v for k,v in report.items() if k!="cases"}),flush=True)
