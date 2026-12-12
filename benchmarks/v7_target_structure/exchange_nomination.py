"""Search the entire legal menu for a privately executable two-move exchange."""
import json
from pathlib import Path
import sys
import time

from benchmarks.v7_target_structure import private_exchange_policy as exchange

forcing, parity, ref = exchange.forcing, exchange.parity, exchange.ref
ID = "local-v7-private-exchange-nomination-2026-11-27-v1"
PLAN = forcing.ROOT / "benchmarks/plans" / (ID + ".json")
OUT = forcing.ROOT / "results" / ID


def floors(result):
    return {key: row["floor"] for key, row in result["worldFloors"].items()}


def select(boards, ordinary):
    """The search sees only the actor's possible boards and its ordinary action."""
    if not boards:
        raise ValueError("empty private input")
    boards = sorted(boards, key=parity.canonical)
    roots = [parity.canonical(board) for board in boards]
    if len(set(roots)) != len(roots):
        raise ValueError("duplicate private boards")
    side = boards[0].turn
    sight = ref.observation(boards[0], side)
    menu = sorted(move.uci() for move in ref.fow_moves(boards[0]))
    for board in boards:
        if board.turn != side or ref.observation(board, side) != sight:
            raise ValueError("input contains an inconsistent private sight")
        if sorted(move.uci() for move in ref.fow_moves(board)) != menu:
            raise ValueError("private menu mismatch")
    if ordinary not in menu:
        raise ValueError("ordinary action is illegal")
    base = exchange.evaluate(boards, ordinary)
    baseline = floors(base)
    selected, policy = ordinary, []
    best = sorted(baseline.values())
    events = {}
    for move in menu:
        if move == ordinary:
            continue
        # Separate policies for each world give the move extra information. Even that
        # upper bound must reach the native floor on each world for dominance to hold.
        for board, root in zip(boards, roots, strict=True):
            upper = floors(exchange.evaluate([board], move))[root]
            if upper < baseline[root] or upper < best[0]:
                events[move] = dict(reason="excludedByBound", witness=root, upper=upper,
                                    ordinary=baseline[root], bestWorst=best[0])
                break
        else:
            result = exchange.evaluate(boards, move)
            values = floors(result)
            score = sorted(values.values())
            dominant = all(values[k] >= baseline[k] for k in roots) and any(values[k] > baseline[k] for k in roots)
            events[move] = dict(reason="complete", histogram=result["floorCounts"], dominant=dominant)
            if dominant and score > best:
                selected, policy, best = move, result["policy"], score
    return dict(ordinary=ordinary, selected=selected, plans=policy, legal=len(menu), decisions=events,
                ordinaryFloors=baseline, bestOrderedFloors=best, privateBoardDigest=parity.fen_digest(roots))


class FollowUp:
    """Consume a certified private continuation once, only after its actual setup."""
    def __init__(self, decision):
        self.setup = decision["selected"]
        self.plan = {tuple(row["sights"]): row["action"] for row in decision["plans"]}

    def choose(self, actual_setup, views, legal, ordinary):
        plan, self.plan = self.plan, {}
        action = plan.get(tuple(views)) if actual_setup == self.setup else None
        return action if action in legal else ordinary


def register():
    case = forcing.read(parity.fixture.PLAN)["fixture"]
    path = forcing.ROOT / case["file"]
    pins = [Path(__file__), Path(exchange.__file__), Path(forcing.__file__), Path(parity.__file__),
            Path(forcing.material.__file__), Path(ref.__file__), path, path.with_name("candidate.jsonl"),
            exchange.PLAN, exchange.OUT, parity.REPORT, parity.fixture.PLAN]
    forcing.write(PLAN, dict(id=ID, pins={str(p.relative_to(forcing.ROOT)): forcing.digest(p) for p in pins},
        inputs="Known engineering fixture at White move 34. Reconstruct all 43 worlds using White's complete private history. The selector receives the reconstructed worlds and the archived ordinary move only. No candidate list, specific piece type, actual rival actions, true board, game outcome, or original fork label enters select().",
        rule="Test every legal setup, including quiet moves, captures and promotions. Enumerate all replies, maximize private leximin values within each same-sight class and use the worst opposing reply per root. Exclude a move early only if its single-world best guaranteed value on a root falls below the ordinary private floor there, or below the incumbent's worst floor across roots. Among alternatives weakly improving every ordinary floor and strictly improving at least one, choose the largest leximin vector of scores, breaking exact ties by UCI order. Use the existing three-ply terminal and material evaluation with a charge for the largest immediate countercapture. Use a stored follow-up only for the matching setup and pair of private sights and when legal.",
        falsification="Log every losing bound and every fully considered setup. Seal the decision, then replay each possible reply to its chosen setup on the true board solely for grading. Reconstruct the scheduled next move by sight, and check all continuing branches for legality and single-use. Nomination of a different move is a valid outcome. This is an in-sample engineering test. New v7 gameplay requires the separate census and a fresh, matched protocol.",
        resources="One local retrospective observation-only readout; measure decision wall time for this Python reference. No training, build, or games."))


def run():
    plan = forcing.read(PLAN)
    assert all(forcing.digest(forcing.ROOT/k) == h for k, h in plan["pins"].items())
    OUT.mkdir()
    case = forcing.read(parity.fixture.PLAN)["fixture"]
    path = forcing.ROOT / case["file"]
    frames = forcing.read(path)["frames"]
    n = case["ply"] // 2 + 1
    private = parity.fixture.history.private_turns(frames, "white", n)
    _, boards, _ = parity.fixture.history.support("white", [(m, v) for _, m, v, _ in private])
    ordinary = json.loads(path.with_name("candidate.jsonl").read_text().splitlines()[n-1])["move"]
    start = time.monotonic()
    decision = select(boards, ordinary)
    decision["seconds"] = time.monotonic() - start
    assert decision["privateBoardDigest"] == forcing.read(parity.REPORT)["endpointSha256"]
    forcing.write(OUT / "decision.json", decision)
    board = ref.FowBoard()
    for frame in frames[1:case["ply"] + 1]:
        board.push_uci(frame["move"])
    actor = board.turn
    board.push_uci(decision["selected"])
    after_setup = ref.observation(board, actor)
    audit = {}
    for reply in ref.fow_moves(board):
        board.push(reply)
        try:
            # The fixture root just followed a capture or pawn move; a repetition
            # draw cannot occur in these two plies.
            terminal = ref.outcome(board, exchange.Counter([ref.position_key(board)]))
            if terminal is None:
                menu = {m.uci() for m in ref.fow_moves(board)}
                views = (after_setup, ref.observation(board, actor))
                pending = FollowUp(decision)
                if decision["plans"]:
                    assert views in pending.plan
                    assert pending.plan[views] in menu
                next_move = pending.choose(decision["selected"], views, menu, None)
                assert pending.choose(decision["selected"], views, menu, None) is None
                assert FollowUp(decision).choose("different move", views, menu, None) is None
                audit[reply.uci()] = dict(continuation=next_move)
            else:
                audit[reply.uci()] = dict(terminal=terminal)
        finally:
            board.pop()
    forcing.write(OUT / "audit.json", dict(protocol=forcing.digest(PLAN),
                  sealed=forcing.digest(OUT / "decision.json"), actualBoardReplies=audit))
    print(decision["selected"], decision["legal"], round(decision["seconds"], 2), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("use register or no arguments")
