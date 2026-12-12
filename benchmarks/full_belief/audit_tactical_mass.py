"""Independently check support on the held moves with the deployed Rust attack scanner."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
import fow_rust
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def verify(study):
    result = read(study/"review.json")
    roster = {g["game"]:g for g in read(study/"roster.json")}
    assert sha(study/"model.json") == result["model"]
    for key in ("game","seed","opening"):
        splits = {s:{g[key] for g in roster.values() if g["split"]==s} for s in ("train","test","transfer")}
        assert all(not(splits[a]&splits[b]) for a,b in (("train","test"),("train","transfer"),("test","transfer")))
    review = {}
    for panel in ("test","transfer"):
        n = Counter()
        missed = []
        for g in read(study/(panel+"-scores.json")):
            source = roster[g["game"]]
            side = source["side"]=="white"
            log = {r["ply"]:r for r in map(json.loads,(ROOT/source["log"]).read_text().splitlines())}
            frames = read(ROOT/g["game"]/"replay.json")["frames"]
            truth = FowBoard()
            steps = {r["ply"]:r for r in g["examples"]}
            for ply,frame in enumerate(frames[:-1]):
                if ply in steps:
                    row = log[ply]
                    moves = sorted(fow_moves(truth),key=lambda m:m.uci())
                    wire = [(m.from_square,m.to_square,m.promotion or 0) for m in moves]
                    roots = row["roots"]
                    scan = fow_rust.king_risk_counts(roots,wire,side,0.050)
                    fact = fow_rust.king_risk_counts([truth.fen(en_passant="fen")],wire,side,0.050)
                    assert scan is not None and fact is not None
                    assert all(a==len(roots) for a,_ in scan) and all(a==1 for a,_ in fact)
                    chosen = [m.uci() for m in moves].index(row["move"])
                    assert scan[chosen][1]/len(roots)==steps[ply]["chosenProb"]["uniform"]
                    assert bool(fact[chosen][1])==steps[ply]["chosenFatal"]
                    guard = row["kingGuard"]["counts"]
                    n.update(turns=1,actions=len(moves),fatal=sum(x[1] for x in fact),chosenFatal=fact[chosen][1])
                    for mv,(_,bad),(_,actual) in zip(moves,scan,fact):
                        if actual and bad==0:
                            n["fatalWithNo32RootWitness"]+=1
                            n["rescuedByLargerGuard"]+=int(guard[mv.uci()][1]>0)
                            missed.append(dict(game=g["game"],ply=ply,move=mv.uci(),chosen=row["move"],
                                               guard=guard[mv.uci()]))
                        if not actual and bad==len(roots):
                            n["safeDespiteUnanimousDanger"]+=1
                truth.push_uci(frames[ply+1]["move"])
                if ply>=120:break
        original=result["panels"][panel]["audit"]
        for k,k2 in (("turns","turns"),("actions","actions"),("fatal","actualExposures"),("chosenFatal","nativeChosenFatal")):
            assert n[k]==original.get(k2,0)
        review[panel]=dict(counts=dict(n),missingWitness=missed)
    return review

if __name__=="__main__":
    with compute_slot("independent native witness audit on sealed tactical forecast panels"):
        study=ROOT/"results/sketch5-tactical-mass-2026-11-18-v1"
        output=ROOT/"results/local-tactical-mass-audit-2026-11-18-v1.json"
        save(output,verify(study))
        print({k:v["counts"] for k,v in read(output).items()})
