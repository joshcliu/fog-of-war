"""Compare private board-panel forecasts of immediate king exposure with referee truth after sealing."""
from collections import Counter
from pathlib import Path
import json
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.review_sighting_player_games import threatened_after, board_text
from benchmarks.submission_composition.study import read, save, sha


def forecast(case, witnesses):
    white = case["side"] == "white"
    private = case["initial"]
    tracker = ObservationTracker(white)
    for i, view in enumerate(private["views"]):
        if i and private["own"][i-1] != "-":
            tracker.record_move(chess.Move.from_uci(private["own"][i-1]))
        tracker.observe(view)
    menu = tracker.legal_moves()
    counts = Counter()
    for w in witnesses:
        board = FowBoard(w["fen"])
        assert observation(board,white) == private["views"][-1] and set(fow_moves(board))==set(menu)
        for m in menu:
            counts[m.uci()] += threatened_after(board,m,white)
    return {m.uci():counts[m.uci()] for m in menu}


def run(source, output, corpus=None):
    check = read(source/"review.json")
    casefile = (corpus or source)/"cases.json"
    expected = read(source/"protocol.json")["cases"] if corpus else check["inputs"]
    assert sha(source/"sealed.json")==check["sealed"] and sha(casefile)==expected
    cases = {c["id"]:c for c in read(casefile)}
    rows = []
    placements = {}
    for result in read(source/"sealed.json"):
        c = cases[result["id"]]
        for arm, receipt in result["arms"].items():
            ws = receipt["initial"]["witnesses"]
            placements[c["id"],arm] = {board_text(FowBoard(w["fen"])) for w in ws}
            rows.append(dict(id=c["id"],arm=arm,size=len(ws),counts=forecast(c,ws) if ws else {}))
    output.mkdir(exist_ok=False)
    save(output/"private-forecasts.json",rows)
    audited = []
    totals = {}
    for row in rows:
        if not row["size"]:continue
        c = cases[row["id"]]
        replay = ROOT/c["source"]/"replay.json"
        assert sha(replay)==c["replayHash"]
        frames = read(replay)["frames"]
        board = FowBoard()
        for frame in frames[1:c["end"]+1]: board.push_uci(frame["move"])
        side = c["side"] == "white"
        assert board.turn==side and observation(board,side)==c["initial"]["views"][-1]
        truth = {m.uci():threatened_after(board,m,side) for m in fow_moves(board)}
        counts = row["counts"]
        assert set(truth)==set(counts)
        exposure = [m for m,y in truth.items() if y]
        missed = [m for m in exposure if not counts[m]]
        actual = frames[c["end"]+1]["move"]
        represented = board_text(board) in placements[c["id"],row["arm"]]
        detail = dict(id=c["id"],arm=row["arm"],moves=len(truth),actualMove=actual,dangerous=len(exposure),realPlacement=represented,
                      ignored=len(missed),ignoredMoves=missed,actualWasDangerous=truth[actual],
                      detectedActualDanger=bool(truth[actual] and counts[actual]),
                      falseAlarms=sum(n>0 and not truth[m] for m,n in counts.items()),
                      allMovesCorrectlyClassified=all(bool(counts[m])==y for m,y in truth.items()))
        audited.append(detail)
        group=totals.setdefault(row["arm"],Counter())
        group["gamesWithPanel"]+=1
        group["realPlacementRepresented"]+=represented
        group["gamesWithAnyTrueDanger"]+=bool(exposure)
        group["gamesWithMissedDanger"]+=bool(missed)
        group["gamesWithExactTacticalClassification"]+=detail["allMovesCorrectlyClassified"]
        group["realPlayedMovesExposingKing"]+=truth[actual]
        group["playedExposuresDetected"]+=detail["detectedActualDanger"]
        for field in ("moves","dangerous","ignored","falseAlarms"): group[field]+=detail[field]
    save(output/"review.json",dict(source=check["sealed"],predictions=sha(output/"private-forecasts.json"),
                                   totals=totals,games=audited))
    print(json.dumps(totals))


if __name__=="__main__":
    with compute_slot("audit tactical implications of sealed private recovery boards"):
        run(Path(sys.argv[1]),Path(sys.argv[2]),Path(sys.argv[3]) if len(sys.argv)>3 else None)

