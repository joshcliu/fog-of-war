"""Measure which real second-turn observations and choices the private plan covers."""
from collections import Counter
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.strategic_options.anytime_history import representatives
from benchmarks.strategic_options.history_plans import root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.reply_forecasts import PLAN
from benchmarks.strategic_options.reserve_panel import LIBRARY, LOCAL
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, save, sha

OUT = ROOT / "results/local-history-plan-reached-views-2026-11-17-v1"


def seal():
    plan = read(PLAN)
    cases = {(c["folder"], c["row"]["ply"]): c for c in read(LOCAL / "private.json")}
    engine = Options(LIBRARY, *model_paths())
    policies = {}
    for idx, case in plan["cases"].items():
        history = cases[case["sourceFolder"], case["ply"]]
        prior = tracker(case["side"] == "white")
        for view in history["views"]:
            prior.observe(view)
        roots = history["row"]["roots"]
        weights = root_weights(prior, roots)
        policies[idx] = {}
        for width, (boards, masses) in [("full", (roots, weights)),
                                        ("eight", representatives(roots, weights, case["side"] == "white"))]:
            solver = weighted_solver(engine, masses)
            policies[idx][width] = {}
            for move in case["actions"]:
                node, reason = solver.evaluate(boards, history["views"][-1], move, monotonic() + 10)
                assert reason == "complete"
                if width == "full":
                    assert abs(node["value"] - case["proposal"]["reference"]["values"][move]) < 1e-9
                policies[idx][width][move] = node["byView"]
    OUT.mkdir(exist_ok=False)
    save(OUT / "policies.json", policies)
    save(OUT / "protocol.json", dict(policyHash=sha(OUT / "policies.json"), planHash=sha(PLAN),
        inputs={str(f.relative_to(ROOT)):sha(f) for f in [Path(__file__), LIBRARY, LOCAL / "private.json", *model_paths()]},
        scoring="Both first moves from all 16 position families, weighted and privately planned. For each continuation reaching our next turn, report exact two-view support and conditional recommendation agreement with v5 for both widths. Exclude terminal paths from the move agreement denominator. Audit legal actions and preventable immediate king exposure post hoc on the real board. Enumerating alternatives uses only history from the original player, before the terminal game lines are opened."))


def immediate_loss(board, reps, side, move):
    child = board.copy(stack=False)
    child.push_uci(move)
    after = reps.copy()
    after[position_key(child)] += 1
    verdict = outcome(child, after)
    return bool(verdict and verdict[0] == ("0-1" if side else "1-0"))


def audit():
    protocol = read(OUT / "protocol.json")
    assert sha(PLAN) == protocol["planHash"] and sha(OUT / "policies.json") == protocol["policyHash"]
    for path, digest in protocol["inputs"].items():
        assert sha(ROOT / path) == digest
    plan = read(PLAN)
    policies = read(OUT / "policies.json")
    games = read(ROOT / plan["output"] / "challenger-review.json")["branches"]
    totals = {w:Counter() for w in ("full","eight")}
    by_action = {a:{w:Counter() for w in totals} for a in ("original","alternative")}
    rows = []
    for game in games:
        moves = game["openingMoves"]
        if len(moves) < 3:
            continue
        idx = str(game["origin"])
        c = plan["cases"][idx]
        board, reps, _, _ = position(plan, c)
        side = board.turn
        views = []
        for a in moves[:2]:
            board.push_uci(a)
            reps[position_key(board)] += 1
            views.append(observation(board, side))
        assert board.turn == side and outcome(board, reps) is None
        legal = {m.uci() for m in fow_moves(board)}
        action_type = "original" if moves[0] == c["native"] else "alternative"
        assert moves[2] in legal
        detail = dict(origin=int(idx), opponent=game["opponent"], repeat=game["repeat"],
                      first=moves[0], reply=moves[1], nativeNext=moves[2])
        for width in totals:
            opt = policies[idx][width][moves[0]].get("|".join(views))
            metrics = Counter(live=1)
            if opt is not None:
                action, mass = opt
                assert action in legal
                new_loss = immediate_loss(board, reps, side, action)
                old_loss = immediate_loss(board, reps, side, moves[2])
                metrics.update(covered=1, agrees=(action == moves[2]), addedImmediateLoss=(new_loss and not old_loss),
                               avoidedImmediateLoss=(old_loss and not new_loss))
                detail[width] = dict(action=action,mass=mass,immediateLoss=new_loss,oldImmediateLoss=old_loss)
            totals[width].update(metrics)
            by_action[action_type][width].update(metrics)
        rows.append(detail)
    result = dict(games=len(games), terminalBeforeNext=len(games)-len(rows), totals=totals,
                  byFirstMove=by_action, rows=rows, policyHash=protocol["policyHash"])
    save(OUT / "review.json", result)
    print(totals)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["seal", "audit"])
    stage = parser.parse_args().stage
    with compute_slot("verify future private observation support from searched roots"):
        (seal if stage == "seal" else audit)()
