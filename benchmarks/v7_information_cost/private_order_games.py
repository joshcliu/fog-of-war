"""Test the first move of the two private move orders with both players then free."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import gzip
import json
from pathlib import Path
from unittest.mock import patch
from benchmarks.v7_information_cost import clock_cost_forks as games, private_move_order as order
from reference.native import NativeBelief

base=order.base
OUT=base.ROOT/"results/local-v7-private-order-games-2026-11-22-v1"


def run():
    OUT.mkdir()
    origin,=[r for r in base.read(order.OUT/"cases.json") if r["passed"]]
    routes=origin["routes"]
    ply=len(routes[0])-4
    assert routes[0][:ply]==routes[1][:ply] and ply==7
    spec=dict(**base.read(order.OUT/"sources.json")[origin["game"]],id=origin["game"],side="black",
              ply=ply,native=routes[0][ply],choice=routes[1][ply])
    assert [spec["native"],spec["choice"]]==["d5d8","b8c6"]
    schedule=[(spec,i,op,2728040001+i) for i in range(6) for op in ("v7","starter")]
    base.save(OUT/"protocol.json",dict(question="From the original position, does playing Nc6 first earn more points than Qd8 when the opponent and our own subsequent moves are free?",
        rules="One preselected source position. Six fresh shared seeds each against v7 and course capture-first, 24 real local continuations in three lanes. Fixed 24 solver passes plus settlement, original 180+2 game clocks. Two private game histories, identical post-intervention clocks, all terminal outcomes and forfeits. Count how often the subsequent complementary move occurs, and report actual next belief times. One structural origin cannot qualify a checkpoint regardless of score.",
        origin=origin,roster=[dict(rep=i,opponent=op,seed=seed) for _,i,op,seed in schedule]))
    binary,pins=games.prepare_engine()
    assert base.hash_file(binary)==base.hash_file(games.study.contested.REFERENCE)
    frames=games.study.frames_of(spec)
    assert [f["move"] for f in frames[1:ply+1]]==routes[0][:ply]
    lib=games.study.OUT/"audit.so"
    assert base.hash_file(lib)==base.read(games.study.OUT/"build.json")["audit"]
    with closing(NativeBelief(False,1_000_000,lib)) as pool:
        order.feed(pool,order.prefix(tuple(routes[0][:ply]))["streams"]["black"])
        spec["positions"]=len(pool.positions)
    base.save(OUT/"manifest.json",dict(release=pins,engine=base.hash_file(binary),study=base.hash_file(Path(__file__)),
              runner=base.hash_file(Path(games.__file__)),snapshot=spec))
    with patch.object(games,"OUT",OUT),ThreadPoolExecutor(max_workers=3) as lanes:
        rows=list(lanes.map(games.pair,schedule))
    result={}
    for op in ("v7","starter"):
        totals=defaultdict(Counter)
        for row in (r for r in rows if r["opponent"]==op):
            for first,second in ((routes[0][ply],routes[1][ply]),(routes[1][ply],routes[0][ply])):
                a=row["arms"][first]
                x=totals[first]
                x["points"]+=a["points"];x["games"]+=1;x["forfeits"]+=bool(a["outcome"]["failedSide"])
                x["nextUpdateSeconds"]+=a["nextUpdate"] or 0;x["nextMeasured"]+=a["nextUpdate"] is not None
                replay=OUT/"forks"/spec["id"]/op/str(row["seed"]-2728040001)/(first+".json.gz")
                assert base.hash_file(replay)==a["sha256"]
                with gzip.open(replay,"rt") as f: frames=json.load(f)["frames"]
                if len(frames)>ply+3:
                    x["nextOwnTurn"]+=1;x["complementPlayed"]+=frames[ply+3]["move"]==second
        result[op]=dict(totals)
    base.save(OUT/"result.json",dict(games=2*len(rows),byOpponent=result))
    print(result,flush=True)


if __name__=="__main__":
    with base.compute_slot("Fork the queen and knight move orders with free opponents"):
        run()
