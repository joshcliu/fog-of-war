"""Audit immediate tactical consequences after blinding the actor to the physical game."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import label, AttackOracle
from benchmarks.opponent_portfolio.review_fidelity import reference
from benchmarks.public_prior.inference import Prior
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read,save,sha

def game(spec,p,hashes):
    path=ROOT/spec["path"]
    assert sha(path)==hashes[spec["game"]]
    replay=read(path)
    side=spec["side"]
    actor=side=="white"
    stream=Stream(side)
    weights={k:v.astype(np.float64) for k,v in Prior(ROOT/p["model"]).weights.items()}
    oracle=AttackOracle(ROOT/p["oracle"])
    b=FowBoard()
    reps=Counter({position_key(b):1})
    records=[]
    for ply,frame in enumerate(replay["frames"][:-1]):
        assert frame["ply"]==ply and outcome(b,reps) is None
        assert frame[side]==observation(b,actor)
        f=stream.observe(frame[side],frame["clocks"][int(not actor)])
        if f is not None and ply>=12:
            menu=f["legal"]
            assert menu==sorted(m.uci() for m in fow_moves(b))
            values=reference(f,weights)
            imitation=menu[int(np.argmax(values))]
            actual=replay["frames"][ply+1]["move"]
            verdict={m:label(b,m,reps) for m in menu}
            accelerated=oracle.get(b.fen(en_passant="fen",promoted=True))
            assert set(accelerated)==set(menu)
            difference={m:[accelerated[m],v] for m,v in verdict.items() if accelerated[m]!=v}
            observations={}
            for m in {actual,imitation}:
                b.push_uci(m)
                king=b.king(actor)
                attackers=[chess.square_name(sq) for sq in b.attackers(not actor,king)] if king is not None else []
                visible=[a for a in attackers if frame[side][chess.parse_square(a)]!="?"]
                observations[m]=dict(verdict=verdict[m],king=chess.square_name(king) if king is not None else None,
                                     attackers=attackers,visibleBefore=visible)
                b.pop()
            records.append(dict(ply=ply,actual=actual,neural=imitation,actions=len(menu),lost=sum(v=="L" for v in verdict.values()),
                                wins=sorted(m for m,v in verdict.items() if v=="W"),details=observations,
                                oracleDifferences=difference))
        own=replay["frames"][ply+1]["move"]
        if f is not None: stream.record(own)
        b.push_uci(own)
        reps[position_key(b)]+=1
    assert observation(b,actor)==replay["frames"][-1][side]
    return dict(game=spec["game"],team=spec["team"],side=side,replay=spec["path"],plies=len(b.move_stack),rows=records)

def review(games):
    records=[r for g in games for r in g["rows"]]
    offers=[r for r in records if r["wins"]]
    losers=[r for r in records if r["lost"]]
    report=dict(games=len(games),turns=len(records),legalMoves=sum(r["actions"] for r in records),
                turnsWithLoss=len(losers),unavoidableImmediateLoss=sum(r["lost"]==r["actions"] for r in losers),
                turnsWithWin=len(offers),oracleDisagreements=sum(len(r["oracleDifferences"]) for r in records))
    for arm in ("actual","neural"):
        losses=[r for r in records if r["details"][r[arm]]["verdict"]=="L"]
        report[arm]=dict(immediateLoss=len(losses),
                         avoidableLoss=sum(r["lost"]<r["actions"] for r in losses),
                         atLeastOneAttackerVisible=sum(bool(r["details"][r[arm]]["visibleBefore"]) for r in losses),
                         forcedWin=sum(r[arm] in r["wins"] for r in offers))
    report["uniformExpected"]=dict(immediateLoss=sum(r["lost"]/r["actions"] for r in records),
                                   forcedWin=sum(len(r["wins"])/r["actions"] for r in offers))
    return report

def main(path):
    p=read(path);out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    specs=read(ROOT/p["origins"])["positions"]
    assert len({s["game"] for s in specs})==len(specs)==60
    hashes={g["id"]:g["sha256"] for g in read(ROOT/p["collection"])["games"] if g["id"] in {s["game"] for s in specs}}
    files=[path,Path(__file__),ROOT/p["origins"],ROOT/p["collection"],ROOT/p["model"],ROOT/p["oracle"],
           ROOT/"benchmarks/early_trap/study.py",ROOT/"benchmarks/early_trap/attack_survey.py",ROOT/"vendor/mit-starter/referee.py"]
    save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in files})
    with ProcessPoolExecutor(p["resources"]["workers"]) as pool:
        games=list(pool.map(partial(game,p=p,hashes=hashes),specs))
    save(out/"games.json",games)
    result=review(games)
    save(out/"review.json",result)
    print(json.dumps(result))

if __name__=="__main__":
    with compute_slot("postdecision audit of expert tactics"):
        main(Path(sys.argv[1]).resolve())
