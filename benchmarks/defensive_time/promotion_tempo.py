"""Test whether one move can force a surviving queen promotion by the next own turn."""
from concurrent.futures import ProcessPoolExecutor
from math import isfinite
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.public_policy.private_stream import Stream
from benchmarks.submission_composition.study import read, save, sha
import json


def certificate(fen, action):
    board=FowBoard(fen)
    actor=board.turn
    board.push_uci(action)
    if board.king(not actor) is None or board.is_attacked_by(not actor,board.king(actor)):
        return False
    rank=chess.BB_RANK_7 if actor else chess.BB_RANK_2
    if not board.pieces_mask(chess.PAWN,actor)&rank:
        return False
    witnessed=False
    for reply in fow_moves(board):
        board.push(reply)
        if board.is_attacked_by(actor,board.king(not actor)):
            board.pop()
            continue  # Capturable enemy king: we win without needing to promote.
        promotions=[m for m in board.generate_pseudo_legal_moves(from_mask=board.pawns)
                    if m.promotion==chess.QUEEN]
        if not promotions:
            return False
        # Available promotions are private legal actions. A fixed choice avoids
        # picking a different, omniscient promotion in indistinguishable worlds.
        move=min(promotions,key=lambda m:(chess.square_file(m.from_square)!=chess.square_file(m.to_square),m.uci()))
        board.push(move)
        safe=(not board.is_attacked_by(not actor,board.king(actor))
              and not board.is_attacked_by(not actor,move.to_square))
        board.pop()
        board.pop()
        if not safe:
            return False
        witnessed=True
    return witnessed


def candidates(row, info):
    g=row.get("kingGuard") or {}
    native=row["move"]
    if (row["source"]!="search" or row["error"] or not g.get("completed")
            or (g["endpoint"],g["digest"])!=(row["ply"],row["digest"])
            or not 4<=len(row["roots"])<=32 or not g["worlds"]
            or not isfinite(g["values"].get(native,float("nan")))
            or g["counts"].get(native)!=[g["worlds"],0] or any(len(a)==5 for a in info["legal"])):
        return []
    actor=info["side"]=="white"
    rank=6 if actor else 1
    options=[]
    for a in info["legal"]:
        m=chess.Move.from_uci(a)
        if (a!=native and info["view"][m.from_square].lower()=="p" and chess.square_rank(m.to_square)==rank
                and isfinite(g["values"].get(a,float("nan"))) and g["values"][a]>=g["values"][native]-.10
                and g["counts"].get(a)==[g["worlds"],0]):
            options.append(a)
    return sorted(options,key=lambda a:(-g["values"][a],a))


def decisions(task):
    folder,item=task
    side=item["color"]
    stream=Stream(side)
    raw={r["ply"]:r for r in map(json.loads,(folder/"candidate.jsonl").read_text().splitlines())}
    eligible=0
    report=None
    for f in read(folder/"replay.json")["frames"][:-1]:
        clock=f["clocks"][int(side=="black")]
        info=stream.observe(f[side],clock)
        if info is None:
            continue
        r=raw[info["ply"]]
        stream.record(r["move"])
        options=candidates(r,info)
        if not options:
            continue
        eligible+=1
        roots=r["roots"]
        for fen in roots:
            b=FowBoard(fen)
            assert b.turn==(side=="white") and observation(b,b.turn)==info["view"]
            assert set(info["legal"])=={m.uci() for m in fow_moves(b)}
        moves=[r["move"],*options]
        fractions={a:sum(certificate(fen,a) for fen in roots)/len(roots) for a in moves}
        best=max(options,key=lambda a:fractions[a])
        if fractions[best]>=.75 and fractions[moves[0]]<=.25:
            report=dict(game=item["id"],seed=item["seed"],side=side,ply=r["ply"],roots=len(roots),
                        moves=[moves[0],best],estimates=fractions,view=info["view"])
            break  # First qualifying switch, irrespective of the actual board.
    return dict(game=item["id"],opportunitiesThroughFirstSwitch=eligible,choice=report)


def main(path):
    plan=read(path)
    with compute_slot(plan["id"]):
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        save(out/"protocol.json",plan)
        for name,pin in plan["hashes"].items():
            assert sha(ROOT/name)==pin,name
        good="8/8/P7/8/8/k7/8/7K w - - 0 1"
        blocked="1r6/8/P7/8/8/k7/8/7K w - - 0 1"
        assert certificate(good,"a6a7") and not certificate(blocked,"a6a7")
        tasks=[]
        for name in plan["cohorts"]:
            base=ROOT/"results"/name
            for g in read(base/"protocol.json")["games"]:
                if g["stage"]=="population":
                    tasks.append((base/g["id"]/"game",g))
        with ProcessPoolExecutor(max_workers=4) as pool:
            records=list(pool.map(decisions,tasks))
        save(out/"private-choices.json",records)
        total={}
        examples=[]
        for (folder,item),record in zip(tasks,records,strict=True):
            name=folder.parents[1].name
            counts=total.setdefault(name,dict(games=0,offers=0,switches=0,verifiedAdvantages=0))
            counts["games"]+=1
            counts["offers"]+=record["opportunitiesThroughFirstSwitch"]
            c=record["choice"]
            if not c:
                continue
            board=FowBoard()
            frames=read(folder/"replay.json")["frames"]
            for f in frames[1:c["ply"]+1]:
                board.push_uci(f["move"])
            assert observation(board,board.turn)==c["view"]
            fen=board.fen(en_passant="fen")
            native,alt=(certificate(fen,a) for a in c["moves"])
            counts["switches"]+=1
            counts["verifiedAdvantages"]+=int(alt and not native)
            examples.append(dict(cohort=name,game=c["game"],seed=c["seed"],ply=c["ply"],moves=c["moves"],
                                 estimates=c["estimates"],fen=fen,native=native,advance=alt))
        families={(x["cohort"],x["seed"]) for x in examples}
        useful=(len(families)>=6 and all(r["switches"]>=2 and
                r["verifiedAdvantages"]>=.75*r["switches"] for r in total.values()))
        save(out/"result.json",dict(cohorts=total,families=len(families),positions=examples,
              eligibleForContinuation=useful,fullGameStrengthMeasured=False))
        print(total,len(families),useful)


if __name__=="__main__":
    main(Path(sys.argv[1]))
