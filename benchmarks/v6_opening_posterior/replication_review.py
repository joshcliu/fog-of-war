"""Independently recount paired games and test which openings each color actually saw."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_opening_posterior.review import read,sha,audit_replay


def audit(folder):
    plan=read(folder/"protocol.json")
    published=read(folder/"summary.json")
    prior=ROOT/plan["candidate"]
    for file in (prior/"table.tsv",prior/"brain",ROOT/plan["reserveBrain"]):
        assert sha(file)==plan["remoteHashes"][str(file.relative_to(ROOT))]
    table=defaultdict(set)
    for line in (prior/"table.tsv").read_text().splitlines():
        key,fen,_=line.split("\t")
        table[key].add(fen)
    cells=defaultdict(Counter)
    starts=defaultdict(Counter)
    samples={}
    pairs=defaultdict(dict)
    roster=read(folder/"fixtures.json")
    assert len({r["id"] for r in roster})==100
    for spec in roster:
        arm,side,seed=spec["arm"],spec["color"],spec["seed"]
        active=(arm=="white-posterior" and side=="white")
        d=folder/"match"/spec["id"]
        score=read(d/"score.json")
        assert read(d/"spec.json")==spec
        receipt=read(d/"receipt.json")
        assert receipt["clock"]==plan["clock"]
        for name,argv in zip(("white","black"),receipt["commands"]):
            runner=plan["candidate"]+"/brain" if name==side else plan["reserveBrain"]
            assert argv[argv.index("--brain")+1].endswith("/"+runner)
            assert argv[argv.index("--role")+1]=="candidate" and argv[argv.index("--rounds")+1]=="0"
            assert int(argv[argv.index("--seed")+1])==spec[name+"Seed"]
            enabled=any(v.startswith("FOW_OPENING_POSTERIOR=") for v in argv)
            assert enabled==(active and name==side)
        game=json.loads(gzip.decompress((d/"replay.json.gz").read_bytes()))
        audit_replay(game,plan["clock"])
        assert game[side]==arm and game["black" if side=="white" else "white"]=="reserve"
        assert game["id"]==spec["id"]
        points=.5 if game["result"]=="1/2-1/2" else float((side=="white")==(game["result"]=="1-0"))
        assert points==score["points"] and score["failedSide"]==game.get("failedSide")
        rows={r["decision"]:r for r in map(json.loads,gzip.decompress((d/(side+".jsonl.gz")).read_bytes()).splitlines())}
        frames=game["frames"]
        moves=[f["move"] for f in frames[1:]]
        cell=cells[arm+" "+side]
        cell.update(games=1,points=points,forfeits=int(bool(game.get("failedSide"))))
        board=referee.FowBoard()
        key=side[0]
        changed=[]
        for ply,frame in enumerate(frames[:8]):
            if ply:
                move=board.parse_uci(frame["move"])
                if board.turn==(side=="white"):key+="|a:"+move.uci()
                board.push(move)
            assert frame[side]==referee.observation(board,side=="white")
            key+="|o:"+frame[side]
            t=1+ply//2
            if board.turn!=(side=="white") or t not in rows:continue
            r=rows[t]
            if r["decisionSource"]=="search":
                assert r["openingKey"]==(active and key in table)
            if r.get("openingMassMoved",0)>1e-8:
                changed.append(t)
                cell["trueBoardRepresented"]+=board.fen(en_passant="fen",promoted=True) in table[key]
        assert changed==score["reweightedTurns"]
        assert not any(r.get("openingKey",False) for t,r in rows.items() if t>4)
        cell.update(changed=len(changed),gamesChanged=int(bool(changed)))
        bucket=starts[arm+" "+side+" "+" ".join(moves[:2])]
        bucket.update(games=1,points=points)
        pairs[seed,side][arm]=(points,moves,spec["id"])
        if side=="white" and active and points in (0,1) and len(moves)<samples.get(str(points),{"plies":9999})["plies"]:
            samples[str(points)]=dict(id=spec["id"],plies=len(moves),moves=moves[:12],last=moves[-3:],
                                     actorViewBeforeLast=frames[-2]["white" if len(moves)%2 else "black"])
    differences={}
    for side in ("white","black"):
        counts=Counter()
        for seed in range(plan["firstSeed"],plan["firstSeed"]+25):
            a,b=[pairs[seed,side][key] for key in ("white-posterior","control")]
            counts["winsVsControl"]+=a[0]>b[0]
            counts["lossesVsControl"]+=a[0]<b[0]
            counts["tiedPoints"]+=a[0]==b[0]
            counts["sameFirstFourPlies"]+=a[1][:4]==b[1][:4]
        differences[side]=counts
    for arm,record in published["arms"].items():
        assert all(cells[arm+" "+side]["points"]==record["byColor"][side] for side in ("white","black"))
    out=dict(cells=cells,matched=differences,openings=starts,examples=samples,summary=published,reviewer=sha(Path(__file__)))
    target=folder/"replay-audit.json"
    if target.exists():assert read(target)==out
    else:target.write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(cells))


if __name__=="__main__":
    with compute_slot("Audit the White-only opening replication"):
        audit(Path(sys.argv[1]))

