"""Recount the held-out Black opening comparison and inspect matched wins and losses."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import sha,save
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.routes import STUDY,LOCAL,describe,summarize


def ending(path):
    with gzip.open(path/"replay.json.gz","rt") as f:
        g=json.load(f)
    frames=g["frames"]
    opening=[r["move"] for r in frames[1:7]]
    if g["reason"]!="King capturable":
        return dict(reason=g["reason"],opening=opening)
    board=referee.FowBoard()
    for r in frames[1:-1]:
        board.push_uci(r["move"])
    victim=board.turn
    view=frames[-2]["white" if victim else "black"]
    assert view==referee.observation(board,victim)
    last=frames[-1]["move"]
    board.push_uci(last)
    attackers=[dict(square=chess.square_name(sq),piece=board.piece_at(sq).symbol(),
                    seenBefore=view[sq]!="?") for sq in board.attackers(not victim,board.king(victim))]
    assert attackers
    return dict(opening=opening,reason=g["reason"],plies=len(frames)-1,lastMove=last,victim="white" if victim else "black",
                king=chess.square_name(board.king(victim)),attackers=attackers,bankBefore=frames[-2]["clocks"][int(not victim)])


def run():
    decision=read(STUDY/"holdout.json")
    audit=read(LOCAL/"audit-246.json")
    assert len(audit["games"])==246
    groups=defaultdict(dict)
    for src,digest,replay,lane in audit["games"]:
        path=ROOT/Path(src).parent
        if path.parent.name!="holdout":
            continue
        assert sha(path/"game.json")==digest and sha(path/"replay.json.gz")==replay
        row=describe(path)
        groups[row["opponent"],row["seed"]][row["arm"]]=row
    assert len(groups)==48 and all(set(r)=={"caro","reserve"} for r in groups.values())
    by_op={};per_seed=Counter();clean=Counter()
    for op in ("frozen","reserve"):
        pairs=[g for (other,_),g in sorted(groups.items()) if op==other]
        assert len(pairs)==24
        stats={a:summarize(pairs,a) for a in ("caro","reserve")}
        for a in stats:
            stats[a]["forfeits"]=Counter(g[a]["failure"] for g in pairs if g[a]["failure"])
            remote=decision["scores"][op][a]
            assert stats[a]["points"]==remote["points"] and sum(stats[a]["forfeits"].values())==remote["forfeits"]
        by_op[op]=stats
        for g in pairs:
            a,c=g["caro"],g["reserve"]
            per_seed[a["seed"]]+=a["points"]-c["points"]
            if not a["failure"] and not c["failure"]:
                clean.update(games=1,caro=a["points"],reserve=c["points"])
    assert len(per_seed)==24 and sum(per_seed.values())==decision["pointDifference"]
    rng=random.Random(6677)
    boot=sorted(sum(rng.choices(list(per_seed.values()),k=24))/48 for _ in range(20000))
    qualified=(boot[499]>0 and all(v["caro"]["points"]>=15 and v["caro"]["points"]-v["reserve"]["points"]>=3
                    and not v["caro"]["forfeits"] and not v["reserve"]["forfeits"] for v in by_op.values()))
    assert qualified==decision["balancedTestQualified"]
    examples={}
    for label,sign in (("gain",1),("loss",-1)):
        choices=[g for g in groups.values() if (g["caro"]["points"]-g["reserve"]["points"])*sign>0 and
                 not g["caro"]["failure"] and not g["reserve"]["failure"]]
        if choices:
            item=min(choices,key=lambda g:(g["caro"]["plies"],g["caro"]["id"]))
            examples[label]={a:dict(id=r["id"],points=r["points"],**ending(STUDY/"holdout"/r["id"])) for a,r in item.items()}
    result=dict(games=96,panels=by_op,cleanPairs=clean,pointDifference=sum(per_seed.values()),
                pairedSeedInterval=[boot[499],boot[19499]],qualified=qualified,examples=examples,
                audit=sha(LOCAL/"audit-246.json"),registeredDecision=sha(STUDY/"holdout.json"),source=sha(Path(__file__)))
    save(LOCAL/"holdout-review.json",result)
    print(json.dumps(dict(panels={k:{a:(r["points"],r["forfeits"],r["thirdBlackDecision"]["positions"]) for a,r in v.items()}
                                             for k,v in by_op.items()},examples=examples,clean=clean,ci=result["pairedSeedInterval"])))


if __name__=="__main__":
    with compute_slot("Independently verify the complete held-out opening comparison"):
        run()
