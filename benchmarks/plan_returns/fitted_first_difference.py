"""Replay each fitted game and isolate swapping only the first differing move."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import statistics

from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.fitted_search_data import PLAN, ROOT, assets, defender, points
from benchmarks.submission_composition.study import read, save, sha
from research.fitted_private_search import FittedSeat, fork_defender
from referee import FowBoard, fow_moves, observation, outcome, position_key


def continuation(board, reps, actor, opponent, move):
    seats = {actor.history.white: actor, opponent.history.white: opponent}
    suffix = []
    while True:
        assert move in fow_moves(board) and len(suffix) < 800
        seats[board.turn].history.tracker.record_move(move)
        board.push(move)
        reps[position_key(board)] += 1
        suffix.append(move.uci())
        end = outcome(board, reps)
        if end:
            return points(end, actor.history.white), suffix
        for side, seat in seats.items():
            seat.history.observe(observation(board, side))
        move, legal = seats[board.turn].choose()
        assert set(legal) == set(fow_moves(board))


def difference(fit, game, paired, checkpoints):
    p, encoder, _, _ = assets()
    side = game["white"]
    seed, rival_seed = game["seeds"]
    assert game["seeds"] == paired["seeds"] and side == paired["white"]
    candidate, control = [FittedSeat(side, encoder, seed, fit, p, checkpoint) for checkpoint in checkpoints]
    rival = defender(not side, rival_seed, fit, game["opponent"], None)
    board = FowBoard()
    reps = Counter({position_key(board): 1})
    row = dict(pair=game["pair"], white=side, opponent=game["opponent"], fit=fit, seeds=game["seeds"])
    for ply, recorded in enumerate(game["moves"]):
        for seat in (candidate, control, rival):
            seat.history.observe(observation(board, seat.history.white))
        assert outcome(board, reps) is None
        if board.turn == side:
            move, legal = candidate.choose()
            alternative, other_legal = control.choose()
            assert legal == other_legal
            active = (candidate, control)
        else:
            move, legal = rival.choose()
            alternative = move
            active = (rival,)
        assert set(legal) == set(fow_moves(board))
        assert move.uci() == recorded and alternative.uci() == paired["moves"][ply]
        if move != alternative:
            actual, witness = continuation(board.copy(stack=False), reps.copy(), candidate.fork(),
                                           fork_defender(rival), move)
            assert witness == game["moves"][ply:] and actual == game["points"]
            changed, suffix = continuation(board.copy(stack=False), reps.copy(), candidate.fork(),
                                            fork_defender(rival), alternative)
            return dict(**row, ply=ply, privateView=candidate.history.tracker.current,
                        actions=[move.uci(), alternative.uci()], points=[actual, changed],
                        controlWholeGame=paired["points"], suffixPlies=[len(witness), len(suffix)])
        for seat in active:
            seat.history.tracker.record_move(move)
        board.push(move)
        reps[position_key(board)] += 1
    assert game["moves"] == paired["moves"] and game["points"] == paired["points"]
    return dict(**row, ply=None, points=[game["points"]]*2, controlWholeGame=paired["points"])


def group(args):
    fit, rival = args
    p = read(PLAN)
    out = ROOT/p["output"]
    paths = [out/f"eval-{fit}-{mode}-{rival}.jsonl" for mode in ("backup", "terminal")]
    checkpoints = [out/f"{fit}-generation-2"/(arm+".npz") for arm in ("backup","terminal")]
    rows = []
    with paths[0].open() as a, paths[1].open() as b:
        for left, right in zip(a,b,strict=True):
            rows.append(difference(fit,json.loads(left),json.loads(right),checkpoints))
    return rows, {str(f.relative_to(ROOT)):sha(f) for f in [*paths,*checkpoints]}


def review():
    p = read(PLAN)
    rows, pins = [], {}
    with ProcessPoolExecutor(4) as pool:
        for batch, hashes in pool.map(group, [(s,r) for s in p["seeds"] for r in ("reward","factored")]):
            rows.extend(batch)
            pins.update(hashes)
    panels = {}
    for rival in ("reward","factored"):
        subset = [r for r in rows if r["opponent"]==rival]
        switched = [r for r in subset if r["ply"] is not None]
        panels[rival] = dict(games=len(subset),disagreements=len(switched),
                             medianDivergencePly=statistics.median(r["ply"] for r in switched),
                             pointsByForcedMove=[sum(r["points"][i] for r in subset) for i in (0,1)],
                             originalHelped=sum(r["points"][0]>r["points"][1] for r in subset),
                             originalHurt=sum(r["points"][0]<r["points"][1] for r in subset))
    destination = ROOT/"results/local-fitted-first-difference-2026-11-16-v1"
    destination.mkdir(exist_ok=False)
    save(destination/"cases.json",rows)
    save(destination/"review.json",dict(panels=panels,pins=pins,source=sha(Path(__file__)),
         cases=sha(destination/"cases.json"),description="Post-hoc paired intervention. Same fitted policy follows both moves, using cloned policy RNG and private histories. No additional tournament games."))
    print(json.dumps(panels))


if __name__ == "__main__":
    with compute_slot("matched fitted-player replay and intervention"):
        review()
