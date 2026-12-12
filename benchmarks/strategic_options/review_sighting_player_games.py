"""Read only completed live games and compare sealed traces with the actual board afterward."""
import argparse
from collections import Counter
from pathlib import Path
from statistics import median
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.review_sighting_witnesses import board_text
from benchmarks.strategic_options.live_sighting_study import starting_panel, verify_witnesses
from benchmarks.submission_composition.study import read, save, sha

VALUES = (0, 1, 3, 3, 5, 9, 0)


def material(board, white):
    return sum(VALUES[p.piece_type]*(1 if p.color == white else -1) for p in board.piece_map().values())


def threatened_after(board, move, side):
    board.push(move)
    try:
        king = board.king(side)
        return king is None or board.is_attacked_by(not side, king)
    finally:
        board.pop()


def search_fens(witnesses):
    """Match Misty's pinned belief_fen spelling, checking private-rule equivalence."""
    canonical = set()
    for record in witnesses:
        exact = FowBoard(record["fen"])
        fen = exact.fen(en_passant="xfen")
        decoded = FowBoard(fen)
        assert exact.turn == decoded.turn and exact.castling_rights == decoded.castling_rights
        assert board_text(exact) == board_text(decoded) and set(fow_moves(exact)) == set(fow_moves(decoded))
        assert all(observation(exact,side)==observation(decoded,side) for side in (True,False))
        canonical.add(fen)
    return canonical


def review_game(folder, spec):
    replay = read(folder/"replay.json")
    result = read(folder/"summary.json")
    assert result["id"] == spec["id"] and result["score"] in (0, .5, 1)
    assert not result["failure"] and not replay.get("failedSide")
    side = spec["color"]
    white = side == "white"
    with (folder/"candidate.jsonl").open() as stream:
        rows = {r["ply"]:r for r in map(json.loads,stream)}
    frames = replay["frames"]
    board = FowBoard()
    attempts, searched = [], []
    empty = []
    final = None
    panel = {}
    preceding_endpoint = None
    for ply in range(len(frames)-1):
        frame = frames[ply]
        chosen = chess.Move.from_uci(frames[ply+1]["move"])
        assert board_text(board) == frame["board"] and chosen in fow_moves(board)
        if board.turn == white:
            row = rows[ply]
            assert row["move"] == chosen.uci() and observation(board,white) == frame[side]
            recovery = row["fullHistoryRecovery"]
            if recovery.get("mode"):
                begin = recovery["fromPly"]
                if recovery["mode"]=="cold":
                    assert begin==0 and not attempts
                    panel = starting_panel()
                else:
                    assert recovery["mode"]=="follow" and preceding_endpoint==begin and ply==begin+2
                assert len(panel)==recovery["startWorlds"]
                actions = [frames[t+1]["move"] if (t%2==0)==white else "-" for t in range(begin,ply)]
                views = [f[side] for f in frames[begin:ply+1]]
                panel = verify_witnesses(recovery,panel,views,actions,white)
                assert len(panel)==recovery["published"]==row["currentWorlds"] and row["mainCurrentWorlds"]==0
                preceding_endpoint = ply
            else:
                assert not recovery["witnesses"] and row["mainCurrentWorlds"]==row["currentWorlds"]
                panel = {}
            if not row["mainCurrentWorlds"]:
                empty.append(ply)
            if recovery.get("mode") == "cold":
                attempts.append(dict(ply=ply,status=recovery["status"],worlds=row["currentWorlds"],
                                     seconds=recovery["seconds"],material=material(board,white)))
            if recovery["witnesses"] and row["source"] in ("search", "search_checkpoint") and row["roots"]:
                roots = {p["fen"] for p in recovery["witnesses"]}
                assert set(row["roots"]) <= search_fens(recovery["witnesses"])
                searched.append(dict(ply=ply,move=chosen.uci(),roots=len(row["roots"]),
                    realPlacementRepresented=any(board_text(FowBoard(f))==frame["board"] for f in roots),
                    realKingExposed=threatened_after(board,chosen,white)))
            if ply == len(frames)-2 and result["score"]==0 and result["reason"]=="King capturable":
                safe = [m.uci() for m in fow_moves(board) if not threatened_after(board,m,white)]
                guard = row.get("kingGuard") or {}
                final = dict(ply=ply,move=chosen.uci(),clock=row["inputClockSeconds"],material=material(board,white),
                             nativeWorlds=row["mainCurrentWorlds"],worlds=row["currentWorlds"],roots=len(row["roots"]),
                             source=row["source"],safeOnTrueBoard=safe,guard=guard.get("counts",{}).get(chosen.uci()))
        board.push(chosen)
    assert board_text(board) == frames[-1]["board"]
    return dict(id=spec["id"],opponent=spec["opponent"],color=side,stage=spec["stage"],seed=spec["seed"],
                points=result["score"],plies=len(frames)-1,emptyDecisions=len(empty),cold=attempts,searches=searched,
                terminalExposure=final,replaySha=sha(folder/"replay.json"),logSha=sha(folder/"candidate.jsonl"))


def run(source, output):
    protocol = read(source/"protocol.json")
    official = read(source/"review.json") if (source/"review.json").exists() else None
    attempts = list(map(json.loads,(source/"attempts.jsonl").read_text().splitlines()))
    admitted = {a["index"] for a in attempts}
    assert len(attempts)==len(admitted) and admitted<=set(range(len(protocol["games"])))
    unplayed = [g["id"] for i,g in enumerate(protocol["games"]) if i not in admitted]
    assert not unplayed or (source/"failure.json").exists()
    failures = []
    entries = []
    for a in attempts:
        spec = protocol["games"][a["index"]]
        folder = source/spec["arm"]/spec["id"]/"game"
        if not a["ok"]:
            score = a.get("game") or {}
            failures.append(dict(id=spec["id"],opponent=spec["opponent"],failedSide=score.get("failure"),
                                 candidateColor=spec["color"],reason=score.get("reason"),plies=score.get("plies"),
                                 awardedPoints=score.get("score")))
        if a.get("game") and not a["game"]["failure"]:
            entries.append(review_game(folder,spec))
    normal = [g for g in entries if g["stage"]=="population"]
    points = Counter()
    for g in normal: points[g["opponent"]] += g["points"]
    if official is not None:
        assert points == official["points"]
    moves = [s for g in normal for s in g["searches"]]
    finals = [g["terminalExposure"] for g in normal if g["terminalExposure"]]
    cold = [c for g in normal for c in g["cold"]]
    summary = dict(normalGamesPlayed=len(normal),playedByOpponent=Counter(g["opponent"] for g in normal),
                   pointsInPlayedGames=points,allQualificationChecksPassed=official is not None,
                   originalFailedAttempts=len(failures),unplayed=len(unplayed),coldAttempts=len(cold),coldStatus=Counter(c["status"] for c in cold),
                   gamesWithEmptyMain=sum(g["emptyDecisions"]>0 for g in normal),
                   gamesThatSearchedRecoveredBoards=sum(bool(g["searches"]) for g in normal),
                   recoveredSearchDecisions=len(moves),actualPlacementRepresented=sum(s["realPlacementRepresented"] for s in moves),
                   coldMedianSeconds=median(c["seconds"] for c in cold) if cold else None,
                   lostToOwnKingExposure=len(finals),exposuresWithMainBoards=sum(f["nativeWorlds"]>0 for f in finals),
                   exposuresWithTrueEscape=sum(bool(f["safeOnTrueBoard"]) for f in finals))
    if official is not None:
        assert summary["gamesThatSearchedRecoveredBoards"] == sum(official["recoveredSearchGames"].values())
    output.mkdir(exist_ok=False)
    save(output/"review.json",dict(summary=summary,attemptsSha=sha(source/"attempts.jsonl"),failedAttempts=failures,unplayed=unplayed,games=entries))
    print(json.dumps(summary))


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("source",type=Path)
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    with compute_slot("audit closed sighting player games against true boards after play"):
        run(args.source,args.output)

