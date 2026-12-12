"""Independently replay private paths and measure the registered clock and king-safety criteria."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]

import chess
from referee import FowBoard, fow_moves, observation, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.suffix_witness.agreement import decision, scores


def verify_path(witness, private, start, white):
    fen, ancestor, moves = witness
    views = private["observations"]
    assert len(moves) == len(views) - start - 1
    board = FowBoard(ancestor)
    assert observation(board, white) == views[start]
    for ply, (origin, target, promotion) in enumerate(moves, start + 1):
        move = chess.Move(origin, target, promotion=promotion or None)
        assert move in fow_moves(board)
        if white == board.turn:
            assert move.uci() == private["ownMoves"][str(ply)]
        board.push(move)
        assert observation(board, white) == views[ply]
    assert position_key(board) == position_key(FowBoard(fen))


def review_case(folder, protocol, case, summary):
    name = case["id"]
    assert summary == read(folder / name / "result.json") and summary["case"] == name
    private = read(ROOT / case["private"])
    source = case["sourceReplay"]
    assert sha(ROOT / source) == protocol["remoteHashes"][source]
    frames = read(ROOT / source)["frames"]
    seal = read(folder / name / "sealed.json")
    side = private["side"]
    white = side == "white"
    views = private["observations"]
    ply = len(views) - 1
    assert views == [f[side] for f in frames[:ply+1]]
    board = FowBoard()
    for index, frame in enumerate(frames[1:ply+1], 1):
        if board.turn == white:
            assert frame["move"] == private["ownMoves"][str(index)]
        board.push_uci(frame["move"])
        assert observation(board, white) == views[index]
    assert board.turn == white and frames[ply+1]["move"] == private["original"]
    assert abs(seal["cap"] - min(private["clock"]/3, max(0.,private["clock"]-2.25))) < 1e-6
    assert 0 <= seal["seconds"] <= seal["cap"]
    checks = {}
    known = set()
    first = None
    for i, layer in enumerate(seal["layers"]):
        witnesses = layer["witnesses"]
        assert 0 <= layer["seconds"] <= seal["seconds"]
        current = {w[0] for w in witnesses}
        assert known <= current and len(witnesses) == len(current)
        for w in witnesses:
            if w[0] not in known:
                verify_path(w, private, seal["checkpoint"], white)
        known = current
        report = decision(witnesses, views[-1], private["legal"], private["original"], checks, float("inf"))
        assert report == layer["report"]
        if report["agreed"] and first is None:
            first = i
    latest = len(seal["layers"])-1 if seal["layers"] else None
    chosen = first if first is not None else latest
    assert (seal["early"], seal["chosen"], seal["latest"]) == (first,chosen,latest)
    assert summary["agreed"] == (first is not None) and len(known) == summary["audited"]
    truth = scores(board.fen(en_passant="fen"), views[-1], private["legal"], float("inf"))
    actual = {"original": private["original"]}
    for arm, idx in (("early",chosen), ("full",latest)):
        move = seal["layers"][idx]["report"]["choice"]["move"] if idx is not None else private["original"]
        assert move == summary[arm]["move"]
        actual[arm] = move
    return dict(case=name, cohort=case["cohort"], ply=ply, mode=summary["mode"], actual=actual,
                exposed={k:bool(truth[m][0]) for k,m in actual.items()},
                sameMove=actual["early"]==actual["full"], witnessed=summary["audited"],
                firstAgreed=summary["agreed"], fullSeconds=summary["full"]["charged"],
                saved=summary["conservativeSaved"], truePlacement=any(FowBoard(f).board_fen()==board.board_fen() for f in known),
                descendants={a:summary[a]["descendants"] for a in ("early","full")},
                twoTurnsAvailable=summary["availableFuture"]>=2)


def cohort(rows):
    stops = [r for r in rows if r["firstAgreed"] and r["saved"] >= .5]
    saved = sum(r["saved"] for r in stops)
    cost = sum(r["fullSeconds"] for r in stops)
    fraction = saved/cost if cost else 0.
    persists = lambda xs: len(xs)>=2 and all(n>0 for n in xs[:2])
    lost = sum(persists(r["descendants"]["full"]) and not persists(r["descendants"]["early"]) for r in rows)
    new_risk = sum(r["exposed"]["early"] and not r["exposed"]["full"] for r in rows)
    return dict(cases=len(rows), worldsFound=sum(bool(r["witnessed"]) for r in rows), certified=sum(r["witnessed"] for r in rows),
                agreements=sum(r["firstAgreed"] for r in rows), meaningfulStops=len(stops),
                stableMoves=sum(r["sameMove"] for r in stops), costReduction=fraction, secondsSaved=saved,
                fullSeconds=sum(r["fullSeconds"] for r in rows), lostPersistence=lost, newExposures=new_risk,
                twoTurnsAvailable=sum(r["twoTurnsAvailable"] for r in rows),
                persisted={a:sum(persists(r["descendants"][a]) for r in rows) for a in ("early","full")},
                changedFromEmergency=sum(r["actual"]["early"]!=r["actual"]["original"] for r in rows),
                exposed={a:sum(r["exposed"][a] for r in rows) for a in ("original","early","full")},
                truePlacement=sum(r["truePlacement"] for r in rows),
                passed=len(stops)>=2 and fraction>=.2 and lost<=1 and new_risk==0)


def main(folder):
    p = read(folder/"protocol.json")
    assert p == read(ROOT / "benchmarks/plans" / (p["id"]+".json"))
    for name, digest in p["hashes"].items():
        assert sha(ROOT/name)==digest, name
    raw = read(folder/"result.json")
    rows = [review_case(folder,p,c,s) for c,s in zip(p["cases"],raw["cases"],strict=True)]
    groups = {key:cohort([r for r in rows if r["cohort"]==key]) for key in sorted({r["cohort"] for r in rows})}
    answer = dict(registered=p["id"], byCohort=groups, passed=all(g["passed"] for g in groups.values()), cases=rows)
    save(folder/"agreement-review.json",answer)
    print(groups, "passed",answer["passed"])


if __name__ == "__main__":
    with compute_slot("verify timing, private witness trajectories, and the danger of each sealed recommendation"):
        main(Path(sys.argv[1]))
