"""Read the published book as a player and independently calculate its worst responses."""
from collections import defaultdict
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha,save
from benchmarks.v5_deadline_reserve.study import read


def run():
    out=ROOT/"results/local-v6-opening-equilibrium-2026-11-19-v1"
    report=read(out/"summary.json")
    policy=read(out/"book.json")
    response={(r["first"],r["afterOwn"],r["beforeSecond"]):r["actions"] for r in policy["responses"]}
    assert sha(out/"book.json")==report["book"]
    by_depth={}
    for depth,leaf in ((4,"leaf-fit.json"),(8,"leaf-test.json")):
        scores=read(out/leaf)
        b=referee.FowBoard()
        floor=defaultdict(float)
        ceilings=defaultdict(lambda:defaultdict(lambda:defaultdict(float)))
        witnesses=defaultdict(list)
        leaf_count=0
        for a in referee.fow_moves(b):
            b.push(a)
            after=referee.observation(b,True)
            for reply in referee.fow_moves(b):
                b.push(reply)
                private=(a.uci(),after,referee.observation(b,True))
                conditional=response.get(private,{})
                if policy["first"].get(a.uci(),0):
                    assert abs(sum(conditional.values())-1)<1.e-8
                assert not set(conditional)-{m.uci() for m in referee.fow_moves(b)}
                for c in referee.fow_moves(b):
                    b.push(c)
                    score=scores[b.fen(en_passant="fen")]
                    val=math.tanh(score/400)
                    path_prob=policy["first"].get(a.uci(),0)*conditional.get(c.uci(),0)
                    floor[reply.uci()]+=path_prob*val
                    if path_prob:
                        witnesses[reply.uci()].append(dict(moves=[a.uci(),reply.uci(),c.uci()],probability=path_prob,cp=score))
                    ceilings[a.uci()][private][c.uci()]+=val*policy["black"].get(reply.uci(),0)
                    b.pop()
                    leaf_count+=1
                b.pop()
            b.pop()
        assert leaf_count==report["cases"]
        upper={a:sum(max(m.values()) for m in views.values()) for a,views in ceilings.items()}
        min_reply=min(floor,key=floor.get)
        max_first=max(upper,key=upper.get)
        by_depth[depth]=dict(white=min(floor.values()),black=-max(upper.values()),worstBlackReply=min_reply,
                             worstWhiteFirst=max_first,witness=witnesses[min_reply])
    assert abs(by_depth[4]["white"]-report["fittedValue"])<1.e-7
    assert abs(by_depth[4]["white"]+by_depth[4]["black"])<1.e-7
    for seat in ("white","black"):
        assert abs(by_depth[8][seat]-report["comparisons"][seat]["guaranteedUtility"])<1.e-8
    save(out/"review.json",dict(depths=by_depth,book=report["book"],source=sha(Path(__file__)),summary=sha(out/"summary.json")))
    print(by_depth)


if __name__=="__main__":
    with compute_slot("Read the published opening policy on every legal trajectory"):
        run()
