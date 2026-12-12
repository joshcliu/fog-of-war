"""Verify common-action expansion from both private seats on archived game streams."""
import gzip
import json
import os
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_common_action import build
from benchmarks.v6_deferred_histories import probe
import referee

HERE = Path(__file__).resolve().parent
OUT = ROOT / "results/local-v6-common-action-2026-11-21-v1"


def check_witness(witness):
    parents = [referee.FowBoard(witness[key]) for key in ("origin","companion")]
    assert parents[0].board_fen() != parents[1].board_fen()
    assert parents[0].turn == parents[1].turn
    assert witness["originHistory"] == witness["companionHistory"]
    assert referee.observation(parents[0],parents[0].turn) == referee.observation(parents[1],parents[1].turn)
    menus = [{a.uci() for a in referee.fow_moves(b)} for b in parents]
    assert menus[0] == menus[1] and witness["action"] in menus[0]
    for board in parents:
        board.push_uci(witness["action"])
        assert referee.outcome(board,{referee.position_key(board):1}) is None


def candidate_trial(binary, spec, enabled):
    worker = probe.Worker
    def start(*args):
        with patch.dict(os.environ, {"FOW_COMMON_ACTION":str(int(enabled)), "FOW_PAIR_WITNESS":"1"}):
            return worker(*args)
    with patch.object(probe,"Worker",start):
        return probe.trial(binary,spec,False,False,12)


def run():
    OUT.mkdir(exist_ok=False)
    binary = build.build(probe.BASE, OUT)
    roster = json.loads((probe.LOCAL / "roster.json").read_bytes())
    pins = [*probe.BASE.iterdir(), *HERE.glob("*.py"), HERE/"pairs.inc",HERE/"design.md",
            probe.LOCAL/"roster.json", probe.ENGINE, binary, ROOT/"vendor/mit-starter/referee.py",
            Path(probe.__file__), OUT/"sources/search.hpp"]
    probe.save(OUT/"pins.json",{str(p.relative_to(ROOT)):probe.sha(p) for p in pins if p.is_file()})
    streams=[]
    for i,spec in enumerate(roster):
        name=spec["id"]+"-"+spec["color"]
        folder=OUT/name
        folder.mkdir()
        original_path=probe.LOCAL/name/("run-0.json" if i%2==0 else "run-1.json")
        archived=json.loads(original_path.read_bytes())
        source=ROOT/spec["path"]
        assert probe.sha(source)==spec["sha"]
        frames=json.loads(gzip.decompress(source.read_bytes()))["frames"]
        natural=referee.FowBoard()
        menus={}
        side=spec["color"]=="white"
        for ply,frame in enumerate(frames[:-1]):
            if natural.turn==side:
                menus[1+ply//2]={m.uci() for m in referee.fow_moves(natural)}
                if len(menus)==12: break
            natural.push_uci(frames[ply+1]["move"])
        arms={}
        for enabled in ((False,True) if i%2==0 else (True,False)):
            rows=candidate_trial(binary,spec,enabled)
            probe.save(folder/("paired.json" if enabled else "ordinary.json"),rows)
            assert len(rows)==len(archived)==12
            for a,b in zip(rows,archived):
                assert a["commonAction"] is enabled and a["positions"]==b["positions"]
                assert a["choice"] in menus[a["seq"]]
                assert 0<=a["pairedValueChanges"]<=a["pairedPublications"]
                assert 0<=a["pairedBelowRoot"]<=a["pairedPublications"]
                assert bool(a["pairedPublications"]) == ("pairWitness" in a)
                if not enabled:
                    assert not a["pairedPublications"] and probe.semantics(a)==probe.semantics(b)
                if "pairWitness" in a: check_witness(a["pairWitness"])
            arms[enabled]=rows
        changes=[a["seq"] for a,b in zip(arms[True],arms[False]) if a["choice"]!=b["choice"]]
        streams.append(dict(stream=name,color=spec["color"],movesChanged=changes,
                            witnesses=sum("pairWitness" in r for r in arms[True]),
                            published=sum(r["pairedPublications"] for r in arms[True]),
                            changedLeafValues=sum(r["pairedValueChanges"] for r in arms[True]),
                            belowRoot=sum(r["pairedBelowRoot"] for r in arms[True]),
                            distinctOpening=spec["opening"],
                            pairedSeconds=sum(r["searchSeconds"] for r in arms[True]),
                            ordinarySeconds=sum(r["searchSeconds"] for r in arms[False])))
    changed={s["distinctOpening"] for s in streams if s["movesChanged"]}
    result=dict(streams=streams,privateTurns=12*len(streams),changedOpenings=len(changed),
                changedMoves=sum(len(s["movesChanged"]) for s in streams),
                published=sum(s["published"] for s in streams),verifiedWitnesses=sum(s["witnesses"] for s in streams),
                belowRoot=sum(s["belowRoot"] for s in streams),
                medianTimeRatio=median(s["pairedSeconds"]/s["ordinarySeconds"] for s in streams),
                qualifies=len(changed)>=3 and all(any(s["witnesses"] and s["color"]==color for s in streams)
                                                     for color in ("white","black")),fullGames=0)
    probe.save(OUT/"summary.json",result)
    print(json.dumps({k:v for k,v in result.items() if k!="streams"}))


if __name__ == "__main__":
    with compute_slot("Common actions across distinct V6 worlds"):
        run()
