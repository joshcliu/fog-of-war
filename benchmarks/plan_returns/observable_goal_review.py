"""Replay matched policies and compare their decisions on identical private histories."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
from referee import FowBoard, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.observable_goal_games import PLAN
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.observable_goal_player import GOALS, GoalPlayer, GoalSeat


def attackers_after(board, move, side):
    board.push(move)
    try:
        return list(board.attackers(not side, board.king(side)))
    finally:
        board.pop()


def audit_pair(candidate, comparison, encoder, model, temperature):
    side = candidate["white"]
    assert (side, candidate["pair"], candidate["seeds"]) == (
        comparison["white"], comparison["pair"], comparison["seeds"])
    source, shadow = [GoalSeat(side, encoder, model, arm, candidate["seeds"][0], temperature)
                      for arm in ("return", "marginal")]
    board = FowBoard()
    first = None
    last = None
    for ply, uci in enumerate(candidate["moves"], 1):
        observation_text = observation(board, side)
        for seat in (source, shadow):
            seat.history.observe(observation_text)
        actual = chess.Move.from_uci(uci)
        if board.turn == side:
            chosen, legal = source.choose()
            alternative, shadow_legal = shadow.choose()
            assert chosen == actual and legal == shadow_legal
            if chosen != alternative:
                phase, goal, _ = source.choices[-1]
                danger = attackers_after(board, chosen, side)
                other_danger = attackers_after(board, alternative, side)
                event = dict(ply=ply, phase=phase, goal=GOALS[goal],
                             played=uci, shadow=alternative.uci(),
                             attackers=[chess.square_name(s) for s in danger],
                             shadowAttackers=[chess.square_name(s) for s in other_danger],
                             hiddenAttackers=[chess.square_name(s) for s in danger if observation_text[s]=="?"])
                if first is None:
                    first = event
                if ply == len(candidate["moves"]):
                    last = event
            for seat in (source, shadow):
                seat.history.tracker.record_move(actual)
        board.push(actual)
    common = 0
    for left, right in zip(candidate["moves"], comparison["moves"]):
        if left != right:
            break
        common += 1
    if first:
        assert common + 1 == first["ply"] and comparison["moves"][common] == first["shadow"]
    else:
        assert candidate["moves"] == comparison["moves"] and candidate["points"] == comparison["points"]
    return dict(white=side, pair=candidate["pair"], seeds=candidate["seeds"],
                score=candidate["points"], matchedScore=comparison["points"],
                plies=len(candidate["moves"]), first=first, last=last)


def main():
    p = read(PLAN)
    out = ROOT / p["output"]
    for name, expected in {**read(out/"game-pins.json"), **read(out/"inputs.json")}.items():
        assert sha(ROOT / name) == expected
    encoder = Player(ROOT/p["encoder"])
    rows = []
    for fit in p["seeds"]:
        model = GoalPlayer(out / f"policy-{fit}.npz")
        for opponent in ("reward", "factored"):
            def games(arm):
                with (out / f"games-{fit}-{arm}-{opponent}.jsonl").open() as stream:
                    return [json.loads(line) for line in stream]
            for source, comparison in zip(games("return"), games("marginal"), strict=True):
                row = audit_pair(source, comparison, encoder, model, p["temperature"])
                rows.append(dict(fit=fit, opponent=opponent, **row))
    assert len(rows) == 192
    first = [r["first"] for r in rows if r["first"]]
    rescued = [r for r in rows if r["score"]==0 and r["last"] and r["last"]["attackers"]
               and not r["last"]["shadowAttackers"]]
    report = dict(games=len(rows), sourceLosses=sum(r["score"]==0 for r in rows),
                  firstDisagreementByPhase=dict(Counter(e["phase"] for e in first)),
                  firstExposesOnlySource=sum(bool(e["attackers"]) and not bool(e["shadowAttackers"]) for e in first),
                  firstExposesOnlyShadow=sum(bool(e["shadowAttackers"]) and not bool(e["attackers"]) for e in first),
                  lastShadowAvoidsImmediateCapture=len(rescued),
                  lastHiddenAttackInThose=sum(bool(r["last"]["hiddenAttackers"]) for r in rescued),
                  examples=[r for r in rescued if r["matchedScore"]==1][:4])
    save(out/"matched-private-replays.json", rows)
    save(out/"play-review.json", report)
    print(json.dumps(report))


if __name__ == "__main__":
    with compute_slot("audit matched four-turn policy games"):
        main()
