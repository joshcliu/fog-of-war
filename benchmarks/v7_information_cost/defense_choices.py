"""Match historical teams to v7 on the same opportunities to defend an exposed piece."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
from random import Random
from statistics import mean
import sys
import time
from types import SimpleNamespace

from benchmarks.v7_information_cost import contested, hidden_backing

chess = hidden_backing.chess
base = contested.base
CACHE = hidden_backing.memory.CACHE
VALUES = hidden_backing.VALUES
PLAN = base.read(Path(__file__).with_name("defense-choice-protocol.json"))
OUT = base.ROOT / "results" / PLAN["id"]


def option_moves(board, counts, view):
    side=board.turn
    enemy=not side
    own=board.occupied_co[side]
    targets=chess.SquareSet(own & (board.bishops|board.knights|board.rooks))
    for sq in sorted(targets,key=lambda s:(-VALUES[board.piece_type_at(s)],s)):
        if board.is_attacked_by(side,sq):
            continue
        difference=VALUES[board.piece_type_at(sq)]+2
        attackers=[a for a in board.attackers(enemy,sq) if board.piece_type_at(a) in (chess.ROOK,chess.QUEEN)
                   and VALUES[board.piece_type_at(a)]>=difference and view[a]!="?"]
        if not attackers:
            continue
        retreat,defend=[],[]
        for move in hidden_backing.fow_moves(board):
            if board.is_capture(move) or move.promotion or board.is_castling(move):
                continue
            board.push(move)
            key=hidden_backing.position_key(board)
            counts[key]+=1
            try:
                if hidden_backing.outcome(board,counts):
                    continue
                if move.from_square==sq:
                    if not board.is_attacked_by(enemy,move.to_square):
                        retreat.append(move.uci())
                    continue
                if sq not in board.attacks(move.to_square) or hidden_backing.observation(board,enemy)[move.to_square]!="?":
                    continue
                for attacker in attackers:
                    capture=chess.Move(attacker,sq)
                    if not board.is_pseudo_legal(capture):
                        continue
                    board.push(capture)
                    ck=hidden_backing.position_key(board);counts[ck]+=1
                    try:
                        reply=chess.Move(move.to_square,sq)
                        if hidden_backing.outcome(board,counts) or not board.is_pseudo_legal(reply):
                            continue
                        board.push(reply)
                        safe=not board.is_attacked_by(enemy,board.king(side))
                        board.pop()
                        if safe:
                            defend.append(move.uci())
                            break
                    finally:
                        counts[ck]-=1;board.pop()
            finally:
                counts[key]-=1;board.pop()
        if retreat and defend:
            return dict(victim=chess.square_name(sq), attackers=[chess.square_name(a) for a in attackers],
                        retreats=sorted(retreat),defenses=sorted(defend))
    return None


def enroll():
    groups=defaultdict(list)
    manifest=base.read(CACHE)
    n=0
    for ref in manifest["games"]:
        p=base.ROOT/ref["path"]
        game=base.read(p)
        greek="white" if game["white"]=="Greek Gift" else "black"
        assert game[greek]=="Greek Gift"
        if game[greek+"Version"]!=33:
            continue
        assert base.hash_file(p)==ref["sha256"] and game["id"]==ref["id"]
        n+=1
        board=hidden_backing.FowBoard()
        counts=Counter({hidden_backing.position_key(board):1})
        frames=game["frames"]
        found=set()
        for ply,frame in enumerate(frames[:-1][:32]):
            seat="white" if board.turn else "black"
            if seat not in found:
                assert frame[seat]==hidden_backing.observation(board,board.turn)
                opts=option_moves(board,counts,frame[seat])
                if opts:
                    panel="Greek Gift" if seat==greek else "opponents"
                    groups[panel,seat].append(dict(**ref,ply=ply,seat=seat,panel=panel,
                        opening=[f["move"] for f in frames[1:9]],**opts))
                    found.add(seat)
            if len(found)==2:break
            board.push(board.parse_uci(frames[ply+1]["move"]))
            counts[hidden_backing.position_key(board)]+=1
    assert n==102
    selected=[]
    for k,options in sorted(groups.items()):
        selected.extend(sorted(options,key=lambda r:sha256(("expert-defender-v1|"+r["id"]).encode()).digest())[:8])
    for i,r in enumerate(selected):r["seed"]=2695236000+i
    base.save(OUT/"opportunities.json",dict(games=n,groups={str(k):len(v) for k,v in groups.items()},roster=selected))
    return selected


def compare(r):
    g=base.read(base.ROOT/r["path"])
    frames=g["frames"][:r["ply"]+2]
    act=frames[-1]["move"]
    e=contested.decisions(contested.REFERENCE,r["seat"],r["seed"],frames)[-1]
    assert e["ply"]==r["ply"]
    source="search"
    if e["choice"]=="-":
        args=SimpleNamespace(brain=str(contested.REFERENCE),engine=str(base.ENGINE),seed=r["seed"],rounds=24)
        standby=base.player.Worker(args,"standby",r["seat"][0])
        try:
            for index,ply in enumerate(range(int(r["seat"]=="black"),r["ply"]+1,2),1):
                end=time.monotonic()+90
                packet=base.player.wire(index,frames[ply-1]["move"] if ply>=2 else "-","-",
                    frames[ply]["clocks"][int(r["seat"]=="black")],end,[f[r["seat"]] for f in frames[max(0,ply-1):ply+1]])
                standby.send(packet)
                reply=standby.read(end)
                assert reply and reply["seq"]==index
            e["choice"]=reply["choice"]
            source="standby"
        finally:
            standby.close()
    board=hidden_backing.FowBoard()
    for frame in frames[1:-1]:board.push(board.parse_uci(frame["move"]))
    assert chess.Move.from_uci(e["choice"]) in hidden_backing.fow_moves(board)
    def classify(move):
        if move in r["defenses"]:return "concealed defense"
        if move in r["retreats"]:return "safe retreat"
        return "other"
    return dict(**r,played=act,native=e["choice"],historicalClass=classify(act),nativeClass=classify(e["choice"]),gameResult=g["result"],source=source)


def grade(rows):
    d=[int(r["historicalClass"]=="concealed defense")-int(r["nativeClass"]=="concealed defense") for r in rows]
    rng=Random(2695235500)
    ci=sorted(mean(rng.choices(d,k=len(d))) for _ in range(3000)) if d else []
    return dict(games=len(rows),families=len({tuple(r["opening"]) for r in rows}),historical=dict(Counter(r["historicalClass"] for r in rows)),
                native=dict(Counter(r["nativeClass"] for r in rows)),additional=sum(d),interval=[ci[74],ci[2924]] if ci else None)


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        roster=enroll()
        pins=base.read(base.OUT/"build.json")
        assert base.hash_file(contested.REFERENCE)==pins["pristine"] and base.hash_file(base.ENGINE)==pins["stockfish"]
        os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(base.MODEL),
                          FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(contested.queen.refinement.PREVIOUS/"inference/benchmarks/v6_tactical_sampler/server.py"),
                          OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows=list(pool.map(compare,roster))
        panels={name:grade([r for r in rows if r["panel"]==name]) for name in ("Greek Gift","opponents")}
        gg,opp=panels.values()
        passed=all(v["games"]>=12 and v["families"]>=8 for v in panels.values()) and gg["additional"]>=4 and gg["interval"][0]>0 and opp["additional"]>=0
        base.save(OUT/"result.json",dict(panels=panels,passed=passed,rows=rows,cache=base.hash_file(CACHE),
            binary=pins["pristine"],code=base.hash_file(Path(__file__)),privateReplayRunner=base.hash_file(Path(contested.__file__))))
        print(panels,flush=True)


if __name__=="__main__":
    main()
