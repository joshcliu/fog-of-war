"""Measure whether opening knowledge predicts field results within identical matchups."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import math
from pathlib import Path
import sys

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.opening_equilibrium.study import PLAN as SOLVE_PLAN
from benchmarks.paper_clock.study import sha, save
from benchmarks.v5_deadline_reserve.study import read

PLAN = ROOT/"benchmarks/plans/local-v6-opening-outcomes-2026-11-19.json"


def knowledge():
    board = referee.FowBoard()
    memberships = [defaultdict(set), defaultdict(set)]
    leaves = {}

    def visit(path, histories):
        if len(path) == 3:
            diagram = board.board_fen()
            for side in (0,1):
                memberships[side][histories[side]].add(diagram)
            leaves[path] = (board.fen(en_passant="fen"), histories)
            return
        for move in referee.fow_moves(board):
            actor = int(board.turn)
            board.push(move)
            assert referee.outcome(board,Counter()) is None
            next_histories = tuple(history + ((move.uci(),) if side == actor else ()) +
                                   (referee.observation(board,bool(side)),)
                                   for side,history in enumerate(histories))
            visit(path+(move.uci(),),next_histories)
            board.pop()

    visit((),tuple((referee.observation(board,bool(side)),) for side in (0,1)))
    table = {}
    for path,(fen,histories) in leaves.items():
        compatible = [memberships[side][histories[side]] for side in (0,1)]
        assert all(fen.split()[0] in s for s in compatible)
        table[path] = (fen, len(compatible[0]), len(compatible[1]), histories)
    return table


def enroll(p, table, scores):
    seen, rows = set(), []
    exclusions = Counter()
    for name in p["manifests"]:
        manifest = read(ROOT/name)
        assert manifest["bothTop20"]
        for entry in manifest["games"]:
            ident = entry["id"]
            if ident in seen:
                continue
            seen.add(ident)
            path = ROOT/entry["path"]
            assert sha(path) == entry["sha256"]
            g = read(path)
            if "Fogitos" in (g["white"],g["black"]):
                exclusions["Fogitos"] += 1
                continue
            if len(g["frames"]) < 4:
                exclusions["short"] += 1
                continue
            frames = g["frames"][:4]
            moves = tuple(f["move"] for f in frames[1:])
            fen, nb, nw, histories = table[moves]
            # Verify that both group lookups use exactly the player's recorded private stream.
            for side, color in enumerate(("black","white")):
                private = []
                for i, frame in enumerate(frames):
                    if i > 0 and i%2==side:
                        private.append(frame["move"])
                    private.append(frame[color])
                assert tuple(private) == histories[side]
            white,black = g["whitePlayerId"],g["blackPlayerId"]
            family = "/".join(sorted((white,black)))
            bucket = int(sha256((p["id"]+":"+family).encode()).hexdigest()[:8],16)%5
            split = "train" if bucket<3 else "validation" if bucket==3 else "test"
            result = {"1-0":1., "0-1":0., "1/2-1/2":.5}[g["result"]]
            clean = g["reason"] in ("King capturable","Threefold repetition","50-move rule","No legal moves")
            context = (white,g["whiteVersion"],black,g["blackVersion"])
            features = [math.tanh(scores[fen]/400), math.log2(nb)-math.log2(nw),int(nw==1)-int(nb==1)]
            rows.append(dict(id=ident,context=context,family=family,features=features,whiteDiagrams=nw,
                             blackDiagrams=nb,clean=clean,moves=moves,score=result,reason=g["reason"],
                             source=entry["sha256"],split=split))
    return rows,exclusions


def comparisons(rows, split, clean=False):
    groups = defaultdict(list)
    for r in rows:
        if r["split"]==split and (not clean or r["clean"]):
            groups[tuple(r["context"])].append(r)
    by_family = defaultdict(list)
    for group in groups.values():
        for a,b in combinations(group,2):
            if a["moves"]==b["moves"] or a["score"]==b["score"]:
                continue
            s = 1 if a["score"]>b["score"] else -1
            by_family[a["family"]].append([s*(x-y) for x,y in zip(a["features"],b["features"])])
    return {f:np.array(cases) for f,cases in sorted(by_family.items())}


def fit(groups, width):
    values = np.vstack(list(groups.values()))[:,:width]
    weights = np.concatenate([np.full(len(rows),1/(len(groups)*len(rows))) for rows in groups.values()])
    scale = np.sqrt(weights @ (values**2))
    scale[scale==0] = 1
    design = values / scale

    def objective(beta):
        margin = design@beta
        return (weights@np.logaddexp(0,-margin) + .05*(beta@beta),
                -(weights*expit(-margin))@design + .1*beta)

    solved = minimize(objective,np.zeros(width),jac=True,method="BFGS",tol=1e-8)
    assert solved.success or max(abs(solved.jac)) < 1e-7, solved.message
    return (solved.x/scale).tolist()


def grade(data, models):
    groups = list(data.values())
    if not groups:
        return dict(families=0, comparisons=0)
    loss = np.array([[np.logaddexp(0,-(v[:,:len(m)]@m)).mean() for m in models] for v in groups])
    diff = loss[:,0]-loss[:,1]
    rng = np.random.default_rng(193301)
    draws = rng.choice(diff,(5000,len(diff)),replace=True).mean(axis=1)
    return dict(families=len(groups),comparisons=sum(map(len,groups)),control=loss[:,0].mean(),
                knowledge=loss[:,1].mean(),gain=diff.mean(),interval=np.quantile(draws,[.025,.975]).tolist(),
                better=int((diff>0).sum()),worse=int((diff<0).sum()))


def run():
    p = read(PLAN)
    out = ROOT/"results"/p["id"]
    out.mkdir(exist_ok=False)
    previous = ROOT/"results"/read(SOLVE_PLAN)["id"]
    assert sha(previous/"leaf-test.json")==read(previous/"summary.json")["test"]
    table = knowledge()
    assert len(table)==8902
    rows,exclusions = enroll(p,table,read(previous/"leaf-test.json"))
    save(out/"roster.json",rows)
    train = comparisons(rows,"train")
    models = [fit(train,1),fit(train,3)]
    save(out/"model.json",dict(coefficient=models,trainingFamilies=list(train),roster=sha(out/"roster.json")))
    results = {s:grade(comparisons(rows,s),models) for s in ("train","validation","test")}
    clean = grade(comparisons(rows,"test",True),models)
    split_families={s:{r["family"] for r in rows if r["split"]==s} for s in results}
    assert all(not(a&b) for a,b in combinations(split_families.values(),2))
    qualified = all(results[s]["families"]>=20 and results[s]["gain"]>=.01 for s in ("validation","test"))
    qualified = bool(qualified and results["test"]["interval"][0]>0 and clean.get("gain",0)>0)
    summary = dict(games=len(rows),eligibilityExclusions=exclusions,counts=Counter(r["split"] for r in rows),
                   terminalReasons=Counter(r["reason"] for r in rows),source=sha(Path(__file__)),protocol=sha(PLAN),
                   payoff=sha(previous/"leaf-test.json"),models=sha(out/"model.json"),
                   corpus={s:sha(ROOT/s) for s in p["manifests"]},splits=results,cleanTest=clean,qualified=qualified)
    save(out/"summary.json",summary)
    print(summary["games"],results,clean,qualified)


if __name__=="__main__":
    with compute_slot("Score opening knowledge on matched historical field outcomes"):
        run()
