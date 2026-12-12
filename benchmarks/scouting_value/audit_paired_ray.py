"""Recount intervention points from individual results and replay all immediate ray captures."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import sys

import chess
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.scouting_value.grade_paired_ray import independent_targets
from benchmarks.scouting_value.paired_ray_trainer import PLAN
from benchmarks.scouting_value.ray_posterior_transfer import DESIGN
from benchmarks.submission_composition.study import read,save,sha
from research.paired_consequences import LineModel,PrivateLines


def verify():
    plan=read(PLAN); out=ROOT/"results"/plan["id"]
    report=read(out/"review.json"); choices=read(out/"choices.json")
    returns=read(out/"return-pins.json")
    totals=defaultdict(Counter)
    original=read(ROOT/plan["twins"])
    family_difference=np.zeros((32,2))
    distinct=set()
    for source,v in returns.items():
        path=ROOT/source
        assert sha(path)==v
        r=read(path);j=r["job"]
        c=original["cases"][str(j["parent"])]
        receipt=choices[c["family"]]
        move=c["actions"][j["action"]]
        y={"1-0":1. if c["side"]=="white" else 0., "0-1":1. if c["side"]=="black" else 0., "1/2-1/2":.5}[r["result"]]
        # The registered common control uses the first private search for BOTH variants.
        # Independently preserve the native action from each archived player as a transport comparison.
        shared=receipt["actions"][0]
        if c["native"]!=shared:
            distinct.add(c["family"])
        assert c["native"] in c["actions"]
        contrast=int(move==receipt["moves"]["paired"])-int(move==c["native"])
        family_difference[c["family"],original["opponents"].index(j["opponent"])]+=contrast*y/4
        for k,action in {"native":shared,"sourceNative":c["native"],**receipt["moves"]}.items():
            if action==move:
                totals[j["opponent"]][k]+=y
    for i,defender in enumerate(original["opponents"]):
        for j,k in enumerate(report["returns"]["methods"]):
            assert totals[defender][k]==report["returns"]["bounds"][0]["points"][i][j]
    transfer=ROOT/"results"/read(DESIGN)["id"]; games=read(transfer/"per-game.json")
    model=LineModel(read(out/"model.json")["line"])
    cases=[]
    for game in games:
        if not game["replies"]:
            continue
        folder=next((ROOT/k).parent for k in game["pins"] if k.endswith("/replay.json"))
        fr=read(folder/"replay.json"); frames=fr["frames"]
        rows={r["ply"]:r for r in map(json.loads,(folder/"opponent.jsonl").read_text().splitlines())}
        for ev in game["replies"]:
            t=ev["ply"];b=FowBoard()
            for f in frames[1:t+1]:b.push_uci(f["move"])
            white=b.turn; side="white" if white else "black"
            move=b.parse_uci(ev["move"]); rep=chess.Move.from_uci(ev["reply"]);target=rep.to_square
            assert target in independent_targets(b,move)
            material={1:1,2:3,3:3,4:5,5:9,6:0}
            diff=sum(v*(len(b.pieces(pt,white))-len(b.pieces(pt,not white))) for pt,v in material.items())
            roots=rows[t]["roots"]
            forecast=next(ray for ray in PrivateLines([f[side] for f in frames[:t+1]],white).rays(ev["move"]) if ray.target==target)
            hit=sum(target in independent_targets(FowBoard(fen),move) for fen in roots)
            assert frames[t+2]["move"]==ev["reply"]
            after=b.copy(stack=False)
            after.push(move);capture=after.parse_uci(ev["reply"]);assert after.is_capture(capture)
            symbols=[after.piece_at(s).symbol() for s in (capture.from_square,capture.to_square)]
            after.push(capture)
            recapture=after.parse_uci(frames[t+3]["move"]) if len(frames)>t+3 else None
            immediately_recaptured=bool(recapture and recapture.to_square==target and after.is_capture(recapture))
            cases.append(dict(game=game["id"],ply=t,privateAttackerSquare=frames[t][side][rep.from_square],
                         move=ev["move"],reply=ev["reply"],attackerVictim=symbols,materialBefore=diff,
                         compatibleRoots=len(roots),lineHits=hit,privateEstimate=model.probability(forecast),
                         nextOwn=None if recapture is None else recapture.uci(),immediatelyRecaptured=immediately_recaptured,
                         result=fr["result"],replay=str((folder/"replay.json").relative_to(ROOT))))
    j=original["jobs"][66];missing=original["cases"][str(j["parent"])]
    assert missing["native"]==choices[missing["family"]]["moves"]["paired"]
    ix=np.random.default_rng(18114731).integers(32,size=(10000,32))
    alt=dict(disagreeingFamilies=sorted(distinct),byDefender=family_difference.mean(axis=0).tolist(),
             pooled=float(family_difference.mean()),interval=np.quantile(family_difference.mean(axis=1)[ix].mean(axis=1),[.025,.975]).tolist())
    result=dict(secondarySourceNativeComparison=alt,pointsAssumingMissingZero=totals,resultsVerified=len(returns),exchanges=cases,
                zeroDecisionDifferenceAddingRaysToTerminal=all(c["moves"]["terminalRays"]==c["moves"]["direct"] for c in choices),
                source=sha(Path(__file__).resolve()),seal=sha(out/"seal.json"),transport=sha(transfer/"review.json"))
    assert len(cases)==read(transfer/"review.json")["counts"]["withRootsImmediateRayCapture"]
    save(out/"independent-audit.json",result)
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("Independent terminal points and actual exchanges audit"):
        verify()
