"""Cross both legal responses with both actual histories under the same continuation seeds."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import itertools
import json
import os
from pathlib import Path
import sys

from benchmarks.greek_gift_model.expert_choice_study import live, replay_private_prefix, audit_frames
from benchmarks.v7_information_cost import refinement
from benchmarks.v6_opponent_history.siblings import path_record

base = refinement.frozen
ROOT = base.ROOT
DESIGN = Path(__file__).with_name("queen-memory-protocol.json")
PLAN = base.read(DESIGN)
OUT = ROOT/"results"/PLAN["id"]
SEEDS = list(range(2695225100,2695225104))
ACTIONS = ("d1e2","e4c3")


def prepare():
    fixture = base.read(ROOT/PLAN["source"])
    assert [r["choice"] for r in fixture["decisions"]] == list(ACTIONS)
    paths = fixture["paths"]
    hist = [path_record(path) for path in paths]
    assert all(item is not None for item in hist)
    legal = [sorted(m.uci() for m in live.referee.fow_moves(board)) for board,_,_ in hist]
    assert legal[0]==legal[1]==fixture["legal"] and set(ACTIONS)<=set(legal[0])
    white = [row[2][True] for row in hist]
    assert white[0][-1] == white[1][-1]
    assert [x for x in white[0] if x.startswith("move ")] == [x for x in white[1] if x.startswith("move ")]
    delta = [(i,j,a,b) for i,(a_view,b_view) in enumerate(zip(*white,strict=True))
             for j,(a,b) in enumerate(zip(a_view,b_view,strict=True)) if a!=b]
    assert len(delta)==1 and delta[0][1]==35 and set(delta[0][-2:])=={"q","-"}
    prefixes = []
    for path in paths:
        g=live.Game()
        for move in path:
            g.clocks[g.seat]=178.
            assert live.commit(g,{"move":move}) is None
        assert g.clocks==[180.,180.] and g.seat==0
        prefixes.append(g.frames)
    base.save(OUT/"inputs.json",dict(paths=paths,viewsDifferAt=delta,legal=legal[0],source=base.hash_file(ROOT/PLAN["source"]),
              native=base.hash_file(base.OUT/"pristine"),protocol=base.hash_file(DESIGN),runner=base.hash_file(Path(__file__))))
    return prefixes


def play(spec,prefixes):
    seed,variant,move=spec
    dest=OUT/f"{seed}-{variant}-{move}"
    dest.mkdir()
    case=dict(side="white",ply=len(prefixes[variant])-1,prefix=prefixes[variant],
              postDecisionClocks=[180.,180.],futureSeeds=[seed],native=move,expert=ACTIONS[1-ACTIONS.index(move)])
    with ExitStack() as scope:
        g,seats,prefix=replay_private_prefix({"stockfish":str(base.ENGINE)},case,base.OUT/"pristine",24,scope)
        assert seats[0].context[1]==move
        base.save(dest/"ordinary.json",prefix[-1])
        assert live.commit(g,{"move":move}) is None and g.clocks==[180.,180.]
        start=len(g.trace)
        outcome=live.play(g,seats,800)
        if outcome is None:
            raise RuntimeError("800-ply horizon")
        live.log_game(dest,"continuation",g,outcome)
        audit_frames(dict(frames=g.frames,**outcome),800)
        pts={"1-0":1.,"0-1":0.,"1/2-1/2":.5}[outcome["result"]]
        record=dict(history=variant,action=move,seed=seed,ordinary=prefix[-1],outcome=outcome,points=pts,
                    remainingPlies=len(g.trace)-start)
        base.save(dest/"score.json",record)
        return record


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        pins=base.read(base.OUT/"build.json")
        rel=base.read(ROOT/"submission/selected/current.json")
        assert pins["archive"]==rel["sha256"]==base.hash_file(ROOT/rel["archive"])
        assert pins["pristine"]==base.hash_file(base.OUT/"pristine") and pins["stockfish"]==base.hash_file(base.ENGINE)
        assert all(base.hash_file(base.MODEL/n)==h for n,h in pins["models"].items())
        os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
        from zipfile import ZipFile
        with ZipFile(ROOT/rel["archive"]) as z:
            for name in z.namelist():
                if name.startswith("benchmarks/") and name.endswith(".py"):
                    assert (refinement.PREVIOUS/"inference"/name).read_bytes()==z.read(name)
        prefixes=prepare()
        specs=sorted(itertools.product(SEEDS,(0,1),ACTIONS),key=lambda s:sha256(str(s).encode()).digest())
        with ThreadPoolExecutor(max_workers=2) as lanes:
            rows=list(lanes.map(lambda spec:play(spec,prefixes),specs))
        points={(r["seed"],r["history"],r["action"]):r["points"] for r in rows}
        changes=[]
        for seed in SEEDS:
            for history in (0,1):
                arms=[r for r in rows if r["seed"]==seed and r["history"]==history]
                assert len(arms)==2 and arms[0]["ordinary"]==arms[1]["ordinary"]
            a,b=ACTIONS
            changes.append([points[seed,0,a]-points[seed,0,b],points[seed,1,b]-points[seed,1,a]])
        cells=[[sum(points[s,h,m] for s in SEEDS) for m in ACTIONS] for h in (0,1)]
        interaction=[(l+r)/2 for l,r in changes]
        failures=sum(bool(r["outcome"].get("failedSide")) for r in rows)
        qualified=(not failures and all(sum(x)>0 for x in zip(*changes)) and sum(v>0 for v in interaction)>=3)
        record=dict(cells=cells,pairedChanges=changes,interaction=interaction,failures=failures,
                    recommendedPolicyPoints=cells[0][0]+cells[1][1],
                    fixedPoints=[sum(c[i] for c in cells) for i in (0,1)],qualifiesForNewOrigins=qualified,rows=rows)
        base.save(OUT/"result.json",record)
        print(json.dumps({k:v for k,v in record.items() if k!="rows"}))


if __name__=="__main__":
    main()
