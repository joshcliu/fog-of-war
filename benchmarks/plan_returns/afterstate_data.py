"""Build move menus from authentic private streams and label alternatives after sealing inputs."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import gzip
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.plan_returns.filter_fit import targets
from benchmarks.submission_composition.study import read,save,sha
from research.afterstate_geometry import projections,relations,certain_loss
from research.full_menu_player import private_view
from research.private_action_returns import History

PLAN=ROOT/"benchmarks/plans/private-afterstate-geometry-2026-11-16-v1.json"
REASONS={"King capturable","Threefold repetition","50-move rule","No legal moves"}


def select(plan):
    split_path=ROOT/plan["splitSource"]
    manifest=read(split_path)
    source=split_path.parent/"private-trajectories.jsonl.gz"
    assert sha(source)==manifest["trajectoriesSha256"] and sha(ROOT/plan["source"])==manifest["sourceManifestSha256"]
    archive={g["id"]:g for g in read(ROOT/plan["source"])["games"]}
    by_split=defaultdict(dict)
    with gzip.open(source,"rt") as stream:
        for line in stream:
            r=json.loads(line)
            if r["prefix"]!="white":
                continue
            game,group=r["game"],r["group"]
            key=hashlib.sha256(f"{plan['samplingSeed']} {group} {game}".encode()).hexdigest()
            choices=by_split[r["split"]]
            choices[group]=min(choices.get(group,(key,game)),(key,game))
    records={}
    families=set()
    for split,count in plan["families"].items():
        chosen=sorted((v,g) for g,v in by_split[split].items())[:count]
        assert len(chosen)==count
        records[split]=[]
        for (key,gid),group in chosen:
            assert group not in families
            families.add(group)
            g=archive[gid]
            records[split].append(dict(id=gid,family=group,path=g["path"],sha256=g["sha256"],offset=int(key[:8],16)%4))
    return records


def verify_projection(board, side, expected):
    truth="".join(board.piece_at(k).symbol() if board.piece_at(k) else "-" for k in chess.SQUARES)
    v=private_view(truth,side)
    known=expected[:64]!=0
    assert np.array_equal(expected[:64][known],v[known])


def fixtures():
    probes=[
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1","e1g1"),
        ("7k/8/8/3pP3/8/8/8/K7 w - d6 0 1","e5d6"),
        ("7k/P7/8/8/8/8/8/K7 w - - 0 1","a7a8n"),
        ("7k/8/8/8/8/8/1q6/KR6 w - - 0 1","b1b2")]
    for fen,action in probes:
        first=FowBoard(fen)
        for black in (False,True):
            board=FowBoard(first.mirror().fen(en_passant="fen")) if black else first.copy()
            side=board.turn
            move=chess.Move.from_uci(action)
            if black:
                move=chess.Move(move.from_square^56,move.to_square^56,move.promotion)
            h=History(side);h.observe(observation(board,side))
            assert move in fow_moves(board)
            ctx,anchors,before,after=projections(h,[move])
            ticks=relations(h,anchors,after)
            assert not np.shares_memory(after,before)
            board.push(move)
            verify_projection(board,side,after[0])
            danger=board.is_attacked_by(not side,board.king(side))
            assert not certain_loss(ticks)[0] or danger
            if not black:
                reference=ctx,ticks
            else:
                assert np.array_equal(reference[0],ctx) and np.array_equal(reference[1],ticks)


def extract(record):
    path=ROOT/record["path"]
    assert sha(path)==record["sha256"]
    g=read(path)
    if g["reason"] not in REASONS:
        return dict(ending=g["reason"],rows=[])
    board=FowBoard();reps=Counter({position_key(board):1})
    histories={color:History(color) for color in (True,False)}
    rows=[]
    for ply,(frame,nxt) in enumerate(zip(g["frames"],g["frames"][1:])):
        assert outcome(board,reps) is None
        for color,h in histories.items():
            view=frame["white" if color else "black"]
            assert view==observation(board,color)
            h.observe(view)
        side=board.turn
        h=histories[side]
        move=chess.Move.from_uci(nxt["move"])
        if ply>=8 and ply%4==record["offset"]:
            moves=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
            assert set(moves)==set(fow_moves(board))
            label=moves.index(move)
            ctx,anchors,before,after=projections(h,moves)
            raw=relations(h,anchors,before)
            projected=relations(h,anchors,after)
            # The referee is used only for labels and this independent consistency check.
            y=targets(board,moves).astype(np.uint8)
            assert not (certain_loss(projected)&~y.astype(bool)).any()
            for idx in {label,(label+1+ply)%len(moves)}:
                board.push(moves[idx])
                verify_projection(board,side,after[idx])
                board.pop()
            rows.append((ctx,raw,projected,y,label,ply))
        h.tracker.record_move(move)
        board.push(move);reps[position_key(board)]+=1
    assert outcome(board,reps)==(g["result"],g["reason"])
    return dict(ending=g["reason"],rows=rows)


def dataset(records):
    examples={};details={}
    with ProcessPoolExecutor(4) as pool:
        for split,inputs in records.items():
            data=[];endings=Counter();used=0
            for record,game in zip(inputs,pool.map(extract,inputs,chunksize=3),strict=True):
                endings[game["ending"]]+=1
                if game["rows"]:
                    used+=1
                data.extend((*row,record["id"]) for row in game["rows"])
            assert used>=.85*len(inputs)
            examples[split]=data
            details[split]=dict(families=len(inputs),used=used,decisions=len(data),endings=endings,
                                legalActions=sum(len(r[0]) for r in data))
    return examples,details


def pack(rows,path):
    contexts,raw,projected,targets_,labels,plies,games=zip(*rows,strict=True)
    lengths=np.asarray([len(x) for x in contexts],dtype=np.int32)
    np.savez_compressed(path,ctx=np.concatenate(contexts),before=np.concatenate(raw),after=np.concatenate(projected),
                        risk=np.concatenate(targets_),start=np.r_[0,lengths.cumsum()],label=np.asarray(labels),
                        ply=np.asarray(plies),game=np.asarray(games))


if __name__=="__main__":
    from benchmarks.compute_slot import compute_slot
    with compute_slot("private afterstate projection and sealed expert menus"):
        p=read(PLAN);out=ROOT/p["output"];out.mkdir(exist_ok=False)
        save(out/"protocol.json",p)
        fixtures()
        records=select(p);save(out/"families.json",records)
        data,details=dataset(records)
        for split,rows in data.items():
            pack(rows,out/(split+".npz"))
        save(out/"data-review.json",dict(splits=details,fixtures=8,source=sha(Path(__file__)),
             geometrySource=sha(ROOT/"research/afterstate_geometry.py"),families=sha(out/"families.json"),
             arrays={s:sha(out/(s+".npz")) for s in data}))
        print(json.dumps(details))
