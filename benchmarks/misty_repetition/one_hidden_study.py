"""Time complete-support plans on fresh private turns, then audit every root and move."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from time import monotonic
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard,fow_moves,position_key,observation,outcome
from research.one_hidden_win import boards, capture, resets
from research.reset_king_proof import find_win
from research.contingent_king_search import verify,search_world
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.conversion_data import digest,opening
from benchmarks.leaf_learning.conversion_fit import family_ids
from benchmarks.early_trap.attack_survey import AttackOracle
from benchmarks.submission_composition.study import read,save,sha

PLAN=Path(__file__).with_name("one_hidden_proof.json")


def roster(p):
    omit={r["id"] for path in p["exclude"] for r in read(ROOT/path)}
    linux=[]
    for pattern in p["linux"]:
        for path in sorted(ROOT.glob(pattern)):
            game=read(path);summary=read(path.with_name("summary.json"))
            actors=[c for c in ("white","black") if game[c].startswith("Fogitos v5")]
            assert len(actors)==1 and not summary["failure"]
            linux.append(dict(id=summary["id"],path=str(path.relative_to(ROOT)),sha256=sha(path),seed=summary["seed"],
                              actors=actors,split="linux",opening=opening(game)))
    assert len(linux)==148
    openings={s["opening"] for s in linux}
    public=[]
    manifest=read(ROOT/p["public"]);assert manifest["bothTop20"]
    for s in sorted(manifest["games"],key=lambda g:digest(p["id"]+g["id"])):
        if s["id"] in omit:
            continue
        path=ROOT/s["path"];op=opening(read(path))
        if op in openings:
            continue
        assert sha(path)==s["sha256"]
        public.append(dict(id=s["id"],path=s["path"],sha256=s["sha256"],opening=op,actors=["white","black"],split="public"))
        if len(public)==400:
            break
    assert len(public)==400
    assert len({s["sha256"] for s in linux+public})==548
    return linux+public


def candidates(spec,game,p):
    frames=game["frames"];board=FowBoard();own_counts={True:16,False:16}
    seen={True:None,False:None};taken=Counter()
    eligible={s:[] for s in spec["actors"]}
    stats=Counter()
    for ply,f in enumerate(frames[:-1]):
        white=board.turn;seat="white" if white else "black"
        for actor,name in ((True,"white"),(False,"black")):
            king="k" if actor else "K"
            if king in f[name]:
                seen[actor]=(f[name].index(king),taken[not actor])
        view=f[seat]
        if seat in eligible:
            stats["turns"]+=1
            enemies=sum(s.isalpha() and s.isupper()!=white for s in view)
            king="k" if white else "K"
            if enemies+1==own_counts[white] and king not in view:
                menu=fow_moves(board)
                if any(resets(view,m) for m in menu):
                    previous=seen[white];distance=taken[not white]-previous[1] if previous else 0
                    eligible[seat].append(dict(ply=ply,white=white,view=view,menu=sorted(m.uci() for m in menu),
                        enemyMen=own_counts[white],last=previous[0] if previous else None,distance=distance))
                    stats["eligible"]+=1
        move=board.parse_uci(frames[ply+1]["move"])
        own_counts[white]-=int(capture(view,move));taken[white]+=1
        assert 1<=own_counts[white]<=16
        board.push(move)
    selected=[c for seat,rows in eligible.items() for c in sorted(rows,key=lambda c:
              digest(p["id"]+spec["id"]+seat+str(c["ply"])))[:2]]
    return stats,selected


def private(spec,p):
    path=ROOT/spec["path"];assert sha(path)==spec["sha256"]
    stats,cases=candidates(spec,read(path),p)
    oracle=AttackOracle(ROOT/p["oracle"]);rows=[]
    for c in cases:
        menu=[chess.Move.from_uci(m) for m in c["menu"]]
        start=monotonic()
        positions=boards(c["white"],c["view"],menu,c["distance"],c["last"])
        assert positions
        support=[b.fen(en_passant="fen") for b in positions]
        # First move is irreversible in all worlds. Only post-move visit counts matter.
        histories=[(b,Counter()) for b in positions]
        moves=[m.uci() for m in menu if resets(c["view"],m)]
        policy,status=find_win(histories,moves,oracle,start+1.5)
        rows.append(dict(**c,support=support,policy=policy,status=status,seconds=monotonic()-start))
    return dict(id=spec["id"],counts=stats,rows=rows)


def grade(item,p):
    spec,record=item
    game=read(ROOT/spec["path"]);frames=game["frames"];white_count=black_count=0;obs_count=0
    board=FowBoard();reps=Counter({position_key(board):1})
    rows={r["ply"]:r for r in record["rows"]};review=[]
    oracle=AttackOracle(ROOT/p["oracle"])
    for i,f in enumerate(frames[:-1]):
        for side, flag in (("white",True),("black",False)):
            assert observation(board,flag)==f[side]
            obs_count+=1
        if i in rows:
            r=rows[i];king=board.king(not board.turn)
            enemies=board.occupied_co[not board.turn].bit_count()
            assert r["enemyMen"]==enemies and f["white" if board.turn else "black"][king]=="?"
            assert position_key(board) in {position_key(FowBoard(s)) for s in r["support"]}
            native=frames[i+1]["move"];proposal=r["policy"]
            g=dict(ply=i,native=native,id=spec["id"],side=board.turn,eligibleMen=enemies,support=len(r["support"]))
            if proposal:
                a=proposal["move"];policy={(v,w):m for v,w,m in proposal["replies"]}
                assert verify(board,a,policy,reps)=="win"
                g.update(choice=a,horizon=proposal["horizon"],recordedAlsoProven=search_world(board,native,reps,oracle) is not None)
            review.append(g)
        board.push_uci(frames[i+1]["move"]);reps[position_key(board)]+=1
    assert outcome(board,reps)==(game["result"],game["reason"])
    return dict(id=spec["id"],views=obs_count,cases=review)


def main():
    p=read(PLAN);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    try:
        specs=roster(p);save(out/"roster.json",specs)
        files=[PLAN,Path(__file__),ROOT/"research/one_hidden_win.py",ROOT/"research/reset_king_proof.py",
               ROOT/"research/contingent_king_search.py",ROOT/p["oracle"],ROOT/"vendor/mit-starter/referee.py"]
        save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in files})
        with ProcessPoolExecutor(4) as pool:
            private_rows=list(pool.map(partial(private,p=p),specs,chunksize=3))
            save(out/"sealed.json",private_rows)
            checks=list(pool.map(partial(grade,p=p),zip(specs,private_rows,strict=True),chunksize=3))
        save(out/"audit.json",checks)
        panels={}
        for panel in ("linux","public"):
            group=[(s,r,g) for s,r,g in zip(specs,private_rows,checks,strict=True) if s["split"]==panel]
            improved=[s for s,r,g in group if any("choice" in c and not c["recordedAlsoProven"] for c in g["cases"])]
            panels[panel]=dict(games=len(group),gamesWithOpportunities=sum(bool(r["rows"]) for s,r,g in group),
                                turns=sum(r["counts"]["turns"] for s,r,g in group),eligibleTurns=sum(r["counts"].get("eligible",0) for s,r,g in group),
                                status=dict(Counter(c["status"] for s,r,g in group for c in r["rows"])),
                                verified=sum(len(g["cases"]) for s,r,g in group),improved=[s["id"] for s in improved],
                                distinctImproved=len(set(family_ids(improved))))
        result=dict(panels=panels,auditedViews=sum(g["views"] for g in checks),seal=sha(out/"sealed.json"),
                    audit=sha(out/"audit.json"),passed=panels["linux"]["distinctImproved"]>=6)
        save(out/"review.json",result);print(result)
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)));raise


if __name__=="__main__":
    with compute_slot("complete fog support for irreversible four-ply wins"):
        main()
