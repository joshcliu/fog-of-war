"""One prospective, role-balanced stock-v10 origin and its matched terminal forks."""
import argparse
import copy
from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path
import random
import runpy
import time

from comparison import ARMS, COLORS, REPEATS, admission, checked_pair, proposal_seed, seeds, sha256
from runtime import OPPONENT, TARGET, build_lab, load_fork, make_seat


def gzip_save(path, obj):
    with gzip.open(path, "xt", encoding="utf-8") as handle:
        json.dump(obj, handle, separators=(",", ":"))


def receive(worker, command, seconds):
    started = time.monotonic()
    worker.send((command + "\n").encode("ascii"))
    result = worker.read(started + seconds)
    return result, time.monotonic() - started


def compare_moves(fork, seat, row, proposal, menus, updates, bank):
    order = list(ARMS)
    random.Random(proposal).shuffle(order)
    answers, elapsed, signatures = {}, {}, {}
    available = bank - min(2., bank * .25)
    for arm in order:
        # Branch setup and UCI/model process restoration are off both clocks.
        clone, receipt = fork.controller.copy_worker(seat.workers[0])
        try:
            signatures[arm] = receipt["signature"]
            command = f"LABWORK {arm} {menus} {updates} {proposal}"
            answer, cost = receive(clone, command, available)
            elapsed[arm] = cost
            if answer is None or cost > available:
                answer = dict(mode=arm, proposalSeed=proposal, complete=False, reason="bank",
                              lastResponse=answer)
            answers[arm] = answer
        finally:
            clone.close()
    if len(set(signatures.values())) != 1:
        raise ValueError("Own seat changed before the second comparison")
    result = checked_pair(answers, row, proposal, menus, updates)
    return dict(**result, proposalSeed=proposal, order=order, answers=answers, workSeconds=elapsed,
                stockWorkerSignature=signatures[order[0]])


def reseed(seats, values):
    receipts = []
    for seat, value in zip(seats, values):
        group = []
        for worker, role in zip(seat.workers, ("candidate", "standby"), strict=True):
            answer, _ = receive(worker, f"LABSEED {value}", 10.)
            if not answer or answer["seed"] != value or answer["role"] != role or not answer["preview"]:
                raise ValueError(("Unacknowledged resume seed", value, role, answer))
            group.append(answer)
        receipts.append(group)
    return receipts


def play_tail(fork, origin, seats, row, move, values, debit, fixed_plies):
    f = fork.family
    branch = copy.deepcopy(origin)
    side = branch.seat
    with ExitStack() as scope:
        copies, receipts = f.clone(seats, scope, side, move)
        signature = [dict(seq=r["seq"], workers=r["workers"]) for r in receipts]
        seed_receipts = reseed(copies, values)
        branch.clocks[side] -= debit
        if branch.clocks[side] <= 0:
            raise ValueError("No clock left after matching diagnostic costs")
        ending = f.commit(branch, row, move)
        if ending:
            raise ValueError(("Illegal proposed move", move, ending))
        after = list(branch.clocks)
        starts = len(branch.trace)
        while True:
            outcome = f.referee.outcome(branch.board, branch.repetitions)
            if outcome:
                ending = dict(result=outcome[0], reason=outcome[1], failedSide=None)
                break
            if fixed_plies is not None and len(branch.trace) - starts >= fixed_plies:
                ending = dict(result="*", reason="qualification", failedSide=None)
                break
            if len(branch.trace) >= 1000:
                ending = dict(result="1/2-1/2", reason="Move limit reached", failedSide=None)
                break
            answer, ending = f.decide(branch, copies)
            if ending:
                break
            ending = f.commit(branch, answer)
            if ending:
                break
    return dict(move=move, signatures=signature, resume=seed_receipts, startClocks=after, ending=ending,
                finalClocks=branch.clocks, frames=branch.frames[len(origin.frames):],
                trace=branch.trace[len(origin.trace):])


def continuation_pairs(fork, args, dest, game, seats, row, moves, debit, fixture):
    ends = []
    repeated = set()
    for repeat in range(REPEATS):
        values = seeds(args.pair, args.color, repeat)
        # Fixtures use a separate seed range. They do not consume field origins.
        if fixture:
            values = [v + 3_040_000 for v in values]
        order = list(ARMS)
        random.Random(values[0]).shuffle(order)
        pair, summaries = {}, {}
        for arm in order:
            tail = play_tail(fork, game, seats, row, moves[arm], values, debit, 2 if fixture else None)
            gzip_save(dest / f"tail-{repeat}-{arm}.json.gz", tail)
            pair[arm] = tail
            summaries[arm] = tail["ending"]
        a, b = (pair[arm] for arm in ARMS)
        if any(a[k] != b[k] for k in ("signatures", "resume", "startClocks")):
            raise ValueError("Fork state, clock or resumed stream mismatch")
        if fixture and (a["ending"] != b["ending"] or len(a["frames"]) != 3 or
                        [v["move"] for v in a["frames"]] != [v["move"] for v in b["frames"]]):
            raise ValueError("Identical fixed-work twin continuations diverged")
        if fixture:
            keys=("strategy","beliefEffective","positions","rootWorlds","iterations","loopExpansions")
            for left,right in zip(a["trace"][1:],b["trace"][1:],strict=True):
                if any(left.get(k)!=right.get(k) for k in keys):
                    raise ValueError(("Fixed-work twin strategy or work differs",repeat))
        preview = tuple(r["preview"] for group in a["resume"] for r in group)
        if preview in repeated:
            raise ValueError("Independent repeats reused native RNG state")
        repeated.add(preview)
        ends.append(dict(repeat=repeat, order=order, seatSeeds=values, results=summaries))
        if any(outcome["failedSide"] is not None for outcome in summaries.values()):
            raise ValueError(("Terminal fork forfeited, retained for review", repeat, summaries))
    return ends


def run(args):
    gate = admission(args.audit)
    directory = Path(args.build).resolve()
    manifest = json.loads((directory / "build.json").read_text())
    fixture = args.stage == "qualify"
    work_fixture = args.stage == "qualify-work"
    if gate != manifest["gate"]:
        raise ValueError("Build belongs to a different opportunity audit")
    if not fixture and not work_fixture:
        for color in COLORS:
            for stage, folder in (("qualify", "qualification"), ("qualify-work", "qualified-work")):
                receipt = json.loads((directory / f"{folder}-{color}/result.json").read_text())
                if (receipt["stage"] != stage or receipt["build"] != sha256(directory / "build.json")
                        or (stage == "qualify-work" and not receipt.get("actualWorkCompleted"))):
                    raise ValueError("Missing both-color qualification for these exact binaries")
    for name in (TARGET, OPPONENT):
        if sha256(directory / f"packages/{name}/bin/brain") != manifest["packages"][name]["brain"]:
            raise ValueError(("Changed native brain", name))
    thp = runpy.run_path(str(directory / f"packages/{TARGET}/thp_policy.py"))["configure"](allow_unsupported=False)
    if thp["disabled"] is not True:
        raise ValueError("Linux release memory policy did not bind")
    fork = load_fork(directory)
    family = fork.family
    values = seeds(args.pair, args.color)
    if fixture:
        if args.pair != 0:
            raise ValueError("One qualification origin per color")
        values = [v + 6_020_000 for v in values]
    if work_fixture:
        if args.pair != 0:
            raise ValueError("One actual-work qualification origin per color")
        values = [v + 6_030_000 for v in values]
    folder = {"qualify": f"qualification-{args.color}", "qualify-work": f"qualified-work-{args.color}",
              "origin": f"origin-{args.pair:02d}-{args.color}"}[args.stage]
    dest = directory / folder
    dest.mkdir(exist_ok=False)
    receipt = dict(stage=args.stage, pair=args.pair, color=args.color, seatSeeds=values, gate=gate,
                   build=sha256(directory / "build.json"), thp=thp)
    fork.save(dest / "start.json", receipt)
    count = dict(opportunities=0, incomplete=0, unavailableSnapshot=0)
    game = None
    try:
        with ExitStack() as scope:
            seats = [make_seat(fork, directory, TARGET if c == args.color else OPPONENT,
                               c, seed, 4 if fixture else 0, scope,
                               {"FOW_BELIEF_THREADS":"1", "FOW_ENGINE_SECONDS":"30", "FOW_WORKERS":"1"}
                               if fixture else None) for c, seed in zip(COLORS, values)]
            game = family.Game()
            while True:
                outcome = family.referee.outcome(game.board, game.repetitions)
                if outcome or len(game.trace) >= 1000:
                    if fixture or work_fixture:
                        raise ValueError("Qualification ended before reaching a fork")
                    receipt.update(disagreement=False, pointGain=0,
                                   terminal=outcome or ("1/2-1/2", "Move limit reached"))
                    break
                side = game.seat
                row, failure = family.decide(game, seats)
                if failure:
                    raise ValueError(("Stock prefix forfeit", failure))
                target = COLORS[side] == args.color
                if target and row["decisionSource"] == "search" and not row.get("pairedAudit"):
                    raise ValueError("Missing stock audit on a completed search")
                opportunity = target and row.get("pairedMismatch", False)
                probe_twin = fixture and target and row["decision"] == 3
                if (opportunity and not fixture) or probe_twin:
                    count["opportunities"] += 1
                    if any(seat.context is None for seat in seats):
                        count["unavailableSnapshot"] += 1
                        if probe_twin:
                            raise ValueError("Busy worker at qualification boundary")
                    else:
                        key = proposal_seed(args.pair, args.color, row["decision"])
                        if probe_twin:
                            decision = dict(changed=True, incomplete={}, workSeconds=dict.fromkeys(ARMS, 0))
                            moves = dict.fromkeys(ARMS, row["move"])
                        else:
                            decision = compare_moves(fork, seats[side], row, key, manifest["menus"],
                                                     manifest["updates"], game.clocks[side])
                            moves = {a: v.get("move", row["move"]) for a, v in decision["answers"].items()}
                        fork.save(dest / f"decision-{row['decision']:04d}.json", decision)
                        if decision["incomplete"]:
                            count["incomplete"] += 1
                        elif work_fixture:
                            twin=compare_moves(fork,seats[side],row,key,manifest["menus"],manifest["updates"],game.clocks[side])
                            fork.save(dest/"same-mode-repeated.json",twin)
                            if twin["incomplete"] or twin["stockWorkerSignature"]!=decision["stockWorkerSignature"]:
                                raise ValueError("Could not reproduce a same-mode LABWORK snapshot")
                            keys=("proposal","originKey","proposalKey","resolvedBefore","resolvedAfter","move",
                                  "published","updates","nodesBefore","nodesAfter","evaluatorCallsBefore","evaluatorCallsAfter")
                            for arm in ARMS:
                                if any(twin["answers"][arm][k]!=decision["answers"][arm][k] for k in keys):
                                    raise ValueError(("Same LABWORK mode changed action, tree work or proposal",arm))
                            receipt.update(actualWorkCompleted=True, decision=row["decision"])
                            break
                        elif decision["changed"]:
                            # All four continuations retain the *stock* search tree. Only
                            # the forced action differs. Charge identical measured work.
                            debit = max(decision["workSeconds"].values())
                            private = json.dumps(game.wire_input[side], separators=(",", ":")).encode()
                            fork.save(dest / "origin.json", dict(ply=len(game.trace), row=row, moves=moves,
                                commonDebit=debit, postStockClocks=game.clocks,
                                privateInputSHA256=hashlib.sha256(private).hexdigest()))
                            gzip_save(dest / "prefix.json.gz", dict(frames=game.frames, trace=game.trace))
                            receipt.update(disagreement=not fixture, repeats=continuation_pairs(
                                fork, args, dest, game, seats, row, moves, debit, fixture))
                            break
                if family.commit(game, row):
                    raise ValueError("Illegal stock move")
            if not (dest / "prefix.json.gz").exists():
                gzip_save(dest / "prefix.json.gz", dict(frames=game.frames, trace=game.trace))
        receipt.update(counts=count)
        fork.save(dest / "result.json", receipt)
    except Exception as exc:
        if game is not None and not (dest / "prefix.json.gz").exists():
            gzip_save(dest / "prefix.json.gz", dict(frames=game.frames, trace=game.trace))
        fork.save(dest / "error.json", dict(error=repr(exc), counts=count))
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", required=True, help="Completed archive of the passing stock audit")
    parser.add_argument("--build", required=True, help="Exclusive directory for this exact lab build")
    commands = parser.add_subparsers(dest="stage", required=True)
    build = commands.add_parser("build")
    build.add_argument("--work-installer", required=True)
    build.add_argument("--installer-sha", required=True)
    build.add_argument("--menus", type=int, required=True)
    build.add_argument("--updates", type=int, required=True)
    for stage in ("qualify", "qualify-work", "origin"):
        cmd = commands.add_parser(stage)
        cmd.add_argument("--color", choices=COLORS, required=True)
        cmd.add_argument("--pair", type=int, default=0)
    opts = parser.parse_args()
    build_lab(opts) if opts.stage == "build" else run(opts)


if __name__ == "__main__":
    main()
