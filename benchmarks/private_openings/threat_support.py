"""Check whether an observed opposing attack was representable on the archived search roots."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def counts(fens, own, reply, side):
    legal = danger = 0
    for fen in dict.fromkeys(fens):
        world = FowBoard(fen)
        assert world.turn == side
        if own not in fow_moves(world):
            continue
        world.push(own)
        if world.is_attacked_by(not side,world.king(side)) or reply not in fow_moves(world):
            continue
        world.push(reply)
        if world.is_attacked_by(side,world.king(not side)):
            continue
        legal += 1
        danger += world.is_attacked_by(not side,world.king(side))
    return dict(roots=len(set(fens)), viable=legal, threatening=danger)


def main():
    plan = read(ROOT / "benchmarks/plans/local-recorded-threat-support-2026-11-14-v1.json")
    population = read(ROOT / plan["population"])
    records = []
    strata = defaultdict(Counter)
    for name in population["gameFolders"]:
        folder = ROOT / name
        paths = [folder/"replay.json",folder/"candidate.jsonl"]
        assert all(sha(p)==population["hashes"][str(p.relative_to(ROOT))] for p in paths)
        game = read(paths[0])
        side = game["id"].endswith("-white")
        label = "white" if side else "black"
        rows = {r["ply"]:r for r in map(json.loads,paths[1].read_text().splitlines())}
        board = FowBoard()
        frames = game["frames"]
        for ply in range(len(frames)-1):
            own = chess.Move.from_uci(frames[ply+1]["move"])
            if board.turn==side and ply + 3 < len(frames) and rows[ply]["roots"]:
                assert rows[ply]["move"] == own.uci() and observation(board,side) == frames[ply][label]
                reply = chess.Move.from_uci(frames[ply+2]["move"])
                real = board.copy(stack=False)
                real.push(own)
                real.push(reply)
                if real.is_attacked_by(not side,real.king(side)):
                    terminal_loss = ply+3 == len(frames)-1 and game["reason"]=="King capturable" and game["result"]==("0-1" if side else "1-0")
                    row=rows[ply]
                    probe=counts(row["roots"],own,reply,side)
                    entry=dict(game=game["id"],ply=ply,source=row["source"],coverage=row["snapshot"]["coverage"],
                               own=own.uci(),reply=reply.uci(),lostOnNextDecision=terminal_loss,**probe)
                    records.append(entry)
                    for key in [entry["coverage"],"all"] + (["lostImmediately"] if terminal_loss else []):
                        summary=strata[key]
                        summary["turns"]+=1
                        summary["zeroViable"]+=int(probe["viable"]==0)
                        summary["zeroThreat"]+=int(probe["threatening"]==0)
                        summary["oneThreat"]+=int(probe["threatening"]==1)
            board.push(own)
    save(ROOT / plan["output"],dict(games=len(population["gameFolders"]),strata=strata,events=records))
    print(dict(strata))


if __name__=="__main__":
    with compute_slot("recorded threats in frozen private search roots"):
        main()
