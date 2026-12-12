"""Fit a portable move distribution for the opponent's represented legal actions."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import numpy as np
from scipy.optimize import minimize
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

PLAN = ROOT/"benchmarks/plans/native-persistent-opponent-2026-11-16-v1.json"
OUTPUT = ROOT/"results/local-native-persistent-opponent-2026-11-16-v1"


@lru_cache(maxsize=None)
def games(study):
    return {g["id"]:g for g in read(ROOT/"results"/study/"protocol.json")["games"]}


def examples(records):
    menus, played, games_index = [], [], []
    for i, record in enumerate(records):
        folder = ROOT/"results"/record["study"]/record["id"]/"game"
        assert sha(folder/"replay.json") == record["replaySha256"] and (folder/"audit.json").is_file()
        game = games(record["study"])[record["id"]]
        white = not game["white"]
        seat = "white" if white else "black"
        replay = read(folder/"replay.json")
        events = [e for e in replay["protocol"]["events"] if e["side"]==seat]
        own = [e["text"][5:] for e in events if e["direction"]=="output" and e["text"].startswith("move ")]
        views = [e["text"] for e in events if e["direction"]=="input" and len(e["text"])==64]
        turns = list(range(int(not white), len(replay["frames"])-1, 2))
        assert own == [replay["frames"][n+1]["move"] for n in turns]
        assert views == [f[seat] for f in replay["frames"][:turns[-1]+1]]
        tracker = ObservationTracker(white)
        flip = 0 if white else 56
        for ply, view in enumerate(views):
            tracker.observe(view)
            if (ply%2==0) != white:
                continue
            move = chess.Move.from_uci(own[ply//2])
            legal = sorted(tracker.legal_moves(), key=lambda m:m.uci())
            assert move in legal
            if ply>=8:
                menus.append([(m.from_square^flip) + 64*(m.to_square^flip) for m in legal])
                played.append(legal.index(move))
                games_index.append(i)
            tracker.record_move(move)
    length = np.array(list(map(len, menus)))
    starts = np.r_[0, length.cumsum()[:-1]]
    return np.concatenate(menus), starts, starts+np.array(played), length, np.array(games_index)


def fit(train):
    keys, starts, choices, length, _ = train
    src, dst = keys%64, keys//64
    def objective(theta):
        logits = theta[src]+theta[64+dst]+theta[128+keys]
        top = np.maximum.reduceat(logits,starts)
        exp = np.exp(logits-np.repeat(top,length))
        z = np.add.reduceat(exp,starts)
        nll = np.sum(np.log(z)+top-logits[choices])
        gradient = exp/np.repeat(z,length)
        gradient[choices] -= 1
        grad = np.concatenate([np.bincount(a,weights=gradient,minlength=n) for a,n in ((src,64),(dst,64),(keys,4096))])
        return nll + theta@theta/2, grad+theta
    result = minimize(objective,np.zeros(4224),jac=True,method="L-BFGS-B",options=dict(maxiter=100))
    assert np.isfinite(result.x).all() and (result.success or result.nit==100)
    keys = np.arange(4096)
    logits = result.x[keys%64]+result.x[64+keys//64]+result.x[128+keys]
    return np.exp(logits-logits.max()), dict(iterations=int(result.nit),message=str(result.message))


def main():
    plan=read(PLAN); families=read(ROOT/plan["families"])
    train,test = families["train"],families["test"]
    for key in ("seed","opening"):
        assert not ({r[key] for r in train}&{r[key] for r in test})
    OUTPUT.mkdir(exist_ok=False)
    training=examples(train)
    odds,optimizer=fit(training)
    assert len(odds)==4096 and (odds>0).all()
    save(OUTPUT/"odds.json",odds.tolist())
    keys,starts,played,length,gids=examples(test)
    weights=odds[keys]
    probs=.95*weights/np.repeat(np.add.reduceat(weights,starts),length)+.05/np.repeat(length,length)
    np.testing.assert_allclose(np.add.reduceat(probs,starts),1.)
    losses=-np.log(probs[played])
    per_style=defaultdict(list)
    for i,r in enumerate(test):
        use=gids==i
        assert use.any()
        per_style[r["opponent"]].append([np.log(length[use]).mean(),losses[use].mean()])
    scores={k:np.mean(v,axis=0).tolist() for k,v in per_style.items()}
    passed=all(v[1]<v[0] for v in scores.values())
    result=dict(passed=passed,trainGames=len(train),testGames=len(test),trainMoves=len(training[1]),testMoves=len(starts),
                scoresUniformThenLearned=scores,optimizer=optimizer,modelSha256=sha(OUTPUT/"odds.json"),
                planSha256=sha(PLAN),familiesSha256=sha(ROOT/plan["families"]),sourceSha256=sha(Path(__file__)))
    save(OUTPUT/"review.json",result)
    print(result)


if __name__=="__main__":
    with compute_slot("fit frozen persistent opponent policy from authentic legal menus"):
        main()
