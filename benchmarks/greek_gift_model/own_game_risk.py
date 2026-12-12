"""Apply the predeclared selector to the native traces of the original 200-game v7 test."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.fit_move_risk import probability
from benchmarks.greek_gift_model.move_risk import choices,select
from benchmarks.greek_gift_model.prepare_defense import prepare_game, hash_file
from benchmarks.greek_gift_model.qualify_opening import HERE,OUT,compute_slot,read,save
from benchmarks.public_policy.private_stream import export_actor


def main():
    model=read(OUT/"private-defense-model.json")
    assert model["qualified"] and model["codeHashes"]["move_risk.py"]==hash_file(HERE/"move_risk.py")
    archive=ROOT/"results/sketch5-v6-tactical-sampler-200-2026-11-21-v1"
    roster=read(archive/"match-roster.json")
    assert len(roster)==len({r["id"] for r in roster})==200
    counts=Counter();changes=[];missing=[];examples=[]
    for spec in roster:
        folder=archive/"match"/spec["id"];side=spec["color"]
        receipt=read(folder/"receipt.json");cmd=receipt["commands"][int(side=="black")]
        assert "FOW_TACTICAL32=tactical" in cmd and receipt["clock"]==[180,2]
        with gzip.open(folder/"replay.json.gz","rt") as f:game=json.load(f)
        turns,truth=prepare_game(game,side);private=export_actor(game,side)
        with gzip.open(folder/(side+".jsonl.gz"),"rt") as f:native=[json.loads(line) for line in f]
        assert len(turns)-1<=len(native)<=len(turns)
        if len(native)<len(turns):
            missing.append(dict(id=spec["id"],ply=turns[-1]["ply"]))
        for d in truth:
            i=d["decision"]-1;f=private[i]["features"];m=turns[i]["committed"];dead=set(d["loses"])
            if len(dead)==len(d["legal"]):
                counts["forced"]+=1;continue
            if i==len(native):
                counts["missingTrace"]+=1
                if m in dead: counts["missingTraceFatal"]+=1
                continue
            n=native[i]
            assert n["decision"]==i+1 and n["move"]==m
            strategy=n.get("strategy",{})
            assert set(strategy)<=set(f["legal"])
            risk=dict(zip(f["legal"],probability(np.asarray(choices(f)),np.array(model["coef"]))))
            candidate=select(m,strategy,risk)
            counts["decisions"]+=1
            counts["nativeFatal"]+=int(m in dead)
            counts["selectorFatal"]+=int(candidate in dead)
            if m in dead:
                counts["fatalWithAnySafeSupport"]+=int(any(p>0 and a not in dead for a,p in strategy.items()))
                counts["fatalWithSubstantialSafeSupport"]+=int(any(p>=.10 and a not in dead for a,p in strategy.items()))
                counts["fatalFlagged"]+=int(risk[m]>=.25)
                counts["fatalFromFallback"]+=int(n["decisionSource"]!="search")
                if d["attacked"]:counts["alreadyUnderAttack"]+=1
            if m!=candidate or m in dead:
                event=dict(id=spec["id"],ply=d["ply"],color=side,native=m,alternative=candidate,attacked=d["attacked"],
                           source=n["decisionSource"],nativeFatal=m in dead,alternativeFatal=candidate in dead,
                           nativeRisk=risk[m],alternativeRisk=risk[candidate],roots=n.get("rootWorlds"),
                           safeSupport=[a for a,p in strategy.items() if p>0 and a not in dead])
                examples.append(event)
                if m!=candidate:changes.append(event)
    report=dict(games=200,counts=counts,changes=changes,examples=examples,missingTerminalRows=missing,
                modelHash=hash_file(OUT/"private-defense-model.json"),rosterHash=hash_file(archive/"match-roster.json"))
    save(OUT/"v7-v6-own-game-defenses.json",report)
    print("200 original games",counts,"changed moves",len(changes),flush=True)


if __name__=="__main__":
    with compute_slot("Check the frozen selector in v7's own 200 historical games against v6"):
        main()
