"""Choose a single continuation for each distinguishable private observation."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
import sys

from benchmarks.v7_target_structure import forcing_material as forcing
from benchmarks.v7_target_structure import forcing_private_parity as parity

ref = forcing.ref
chess = ref.chess
gain = forcing.material.material_gain
WIN = 1000
ID = "local-v7-joint-exchange-policy-2026-11-27-v1"
PLAN = forcing.ROOT / "benchmarks/plans" / (ID + ".json")
OUT = forcing.ROOT / "results" / (ID + ".json")


def end_value(outcome, side):
    if outcome is None:
        return None
    if outcome[0] == "1/2-1/2":
        return 0
    return WIN if outcome[0] == ("1-0" if side else "0-1") else -WIN


@dataclass
class Branch:
    root: str
    reply: str
    values: dict


def choose_common(branches):
    actions = branches[0].values.keys()
    if not all(b.values.keys() == actions for b in branches):
        raise ValueError("legal actions disagree within an observation history")
    # Leximin first protects the worst case. Sort move names for reproducible exact ties.
    return max(sorted(actions), key=lambda a: sorted(b.values[a] for b in branches))


def continuations(board, counts, net, actor):
    values = {}
    for move in ref.fow_moves(board):
        gross = net + gain(board, move)
        key = forcing.material.push(board, move, counts)
        try:
            terminal = end_value(ref.outcome(board, counts), actor)
            if terminal is None:
                # A leaf material score charges even a countercapture that would expose their king.
                terminal = gross - max(gain(board, response) for response in ref.fow_moves(board))
            values[move.uci()] = terminal
        finally:
            forcing.material.pop(board, key, counts)
    return values


def evaluate(boards, action):
    groups = defaultdict(list)
    outcomes = defaultdict(dict)
    location = {}
    for board in boards:
        actor = board.turn
        if board.halfmove_clock != 0:
            raise ValueError("this fixture requires a known irreversible preceding move")
        counts = Counter([ref.position_key(board)])
        root = parity.canonical(board)
        king = board.king(not actor)
        location[root] = chess.square_name(king)
        move = chess.Move.from_uci(action)
        if move not in ref.fow_moves(board):
            raise ValueError("setup is illegal")
        paid = gain(board, move)
        setup_key = forcing.material.push(board, move, counts)
        try:
            terminal = end_value(ref.outcome(board, counts), actor)
            if terminal is not None:
                outcomes[root]["end"] = terminal
                continue
            setup_sight = ref.observation(board, actor)
            for reply in ref.fow_moves(board):
                net = paid - gain(board, reply)
                key = forcing.material.push(board, reply, counts)
                try:
                    terminal = end_value(ref.outcome(board, counts), actor)
                    if terminal is not None:
                        outcomes[root][reply.uci()] = terminal
                    else:
                        new_sight = ref.observation(board, actor)
                        groups[setup_sight, new_sight].append(Branch(
                            root, reply.uci(), continuations(board, counts, net, actor)))
                finally:
                    forcing.material.pop(board, key, counts)
        finally:
            forcing.material.pop(board, setup_key, counts)
    policy = []
    for sights, branches in sorted(groups.items()):
        chosen = choose_common(branches)
        policy.append(dict(sights=sights, action=chosen, continuations=len(branches)))
        for branch in branches:
            outcomes[branch.root][branch.reply] = branch.values[chosen]
    floors = {}
    for root, replies in sorted(outcomes.items()):
        worst = min(replies.values())
        floors[root] = dict(king=location[root], floor=worst,
                            worstReplies=sorted(m for m, v in replies.items() if v == worst))
    return dict(policy=policy, worldFloors=floors, floorCounts=Counter(r["floor"] for r in floors.values()))


def register():
    files = [Path(__file__), Path(forcing.__file__), Path(forcing.material.__file__), Path(ref.__file__),
             Path(parity.__file__), parity.PLAN, parity.REPORT, parity.SEALED, parity.fixture.PLAN]
    forcing.write(PLAN, dict(id=ID, pins={str(p.relative_to(forcing.ROOT)): forcing.digest(p) for p in files},
        fixture="Previously identified 34.Nf6 and played 34.a6 on the same independently verified 43 White belief states.",
        rules="Evaluate both setups against all legal opponent replies. Use the same follow-up move whenever both sights after our setup and after their reply are identical. For every legal follow-up, take the net material change through that move less the largest immediate enemy capture or promotion anywhere. Score referee terminals through our follow-up as win/draw/loss (1000/0/-1000). For each observation pair maximize the sorted vector of branch scores from worst to best. Choose lexicographically first on exact ties. Score each starting board by the worst legal defender reply to the resulting common policy. Report all boards, group by the independently sealed single-board certificate, and compare with the played move on each identical board. No rollout frequencies or terminal game-point claims.",
        decision="Diagnostic on one historical non-v7 fixture. Only pointwise dominance across all 43 boards would support preferring the fork independent of root weights under this measure. Preserve the previous four-family/four-point v7 census gate before target forks or match claims.",
        resources="One single-process, small private-fixture reader. No timed game, engine search, parameter sweep or opponent training."))


def run():
    protocol = forcing.read(PLAN)
    assert all(forcing.digest(forcing.ROOT / k) == h for k, h in protocol["pins"].items())
    negative = [Branch("1", "x", {"a": 6, "b": 0}), Branch("2", "y", {"a": -3, "b": 0})]
    assert choose_common(negative) == "b"
    assert choose_common([negative[0]]) == "a"
    case = forcing.read(parity.fixture.PLAN)["fixture"]
    frames = forcing.read(forcing.ROOT / case["file"])["frames"]
    turns = parity.fixture.history.private_turns(frames, "white", case["ply"] // 2 + 1)
    _, boards, _ = parity.fixture.history.support("white", [(last, views) for _, last, views, _ in turns])
    parity_report = forcing.read(parity.REPORT)
    assert parity_report["identicalEndpoint"] and parity.fen_digest(parity.canonical(b) for b in boards) == parity_report["endpointSha256"]
    native, fork = "a5a6", case["action"]
    arms = {m: evaluate(boards, m) for m in (native, fork)}
    comparison = []
    for b in boards:
        root = parity.canonical(b)
        certificate = forcing.certify([(b, Counter([ref.position_key(b)]))], chess.Move.from_uci(fork))
        a, f = [arms[m]["worldFloors"][root]["floor"] for m in (native, fork)]
        comparison.append(dict(root=root, certified=bool(certificate), native=a, fork=f, difference=f-a))
    assert sum(r["certified"] for r in comparison) == forcing.read(parity.SEALED)["moves"][fork]["singleBoardPasses"]
    wins = sum(r["difference"] > 0 for r in comparison)
    losses = sum(r["difference"] < 0 for r in comparison)
    report = dict(arms=arms, comparison=comparison, improves=wins, worsens=losses,
                  ties=len(boards)-wins-losses, pointwiseDominates=wins > 0 and losses == 0,
                  protocol=forcing.digest(PLAN))
    forcing.write(OUT, report)
    print({m: arms[m]["floorCounts"] for m in arms}, wins, losses, flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["register"]:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit("use register or no arguments")
