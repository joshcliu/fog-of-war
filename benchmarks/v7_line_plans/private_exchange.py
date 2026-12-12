"""Measure what each player could establish before committing to a material exchange."""
from collections import Counter
from contextlib import closing
import gzip
import hashlib
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import private_turns
from benchmarks.v7_line_plans import exposure, study
from benchmarks.v7_target_structure import pinned_recapture_archive as archive
from benchmarks.v7_target_structure.concealed_material import chess, material_gain, ref

sys.path.append(str(study.ROOT / "agent"))
from reference.native import LIBRARY, NativeBelief


ID = "local-v7-hidden-recapture-exchanges-2026-11-27-v1"
PLAN = study.PLAN.with_name(ID + ".json")
OUT = study.OUT.with_name(ID)
EXAMPLE = study.OUT / "selection/00-white-pin-target/game.json.gz"
ROSTER = archive.study.archive.PLAN


def support(side, turns):
    """Receive only this seat's prior moves and the private views delivered in order."""
    sizes = []
    with closing(NativeBelief(side == "white", capacity=20000)) as belief:
        for previous, views in turns:
            if previous != "-":
                belief.record_move(chess.Move.from_uci(previous))
            for view in views:
                belief.observe(view)
            sizes.append(len(belief.positions))
        boards = list(belief.positions.values())
    fens = sorted(b.fen(en_passant="fen", promoted=True) for b in boards)
    if len(set(fens)) != len(fens):
        raise ValueError("Duplicate states in private support")
    return sizes, boards, hashlib.sha256("\n".join(fens).encode()).hexdigest()


def king_exposed(board):
    king = board.king(not board.turn)
    return king is None or board.is_attacked_by(board.turn, king)


def counter_gain(board, reply):
    """After an irreversible capture, count even the opponent's best off-square capture."""
    gain = material_gain(board, reply)
    board.push(reply)
    try:
        if king_exposed(board):
            return None
        replies = ref.fow_moves(board)
        if not replies:
            return gain
        return gain - max(material_gain(board, move) for move in replies)
    finally:
        board.pop()


def moving_risk(boards, setup):
    risks, sources = Counter(), Counter()
    for board in boards:
        move = board.parse_uci(setup)
        paid = material_gain(board, move)
        before = ref.observation(board, board.turn)
        board.push(move)
        if king_exposed(board):
            risks["ownKingExposed"] += 1
        else:
            hidden = False
            best = 0
            for reply in list(board.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[move.to_square])):
                gain = counter_gain(board, reply)
                if gain is None:
                    continue
                best = max(best, gain - paid)
                if gain - paid >= 3:
                    sources[reply.uci()] += 1
                    hidden |= before[reply.from_square] == "?"
            risks["anyCleanCapture"] += best >= 3
            risks["hiddenCleanCapture"] += hidden
            risks["sumPositiveNet"] += best
        board.pop()
    return dict(boards=len(boards), counts=dict(risks), byReply=dict(sources))


def example():
    with gzip.open(EXAMPLE, "rt") as f:
        game = json.load(f)
    reports = {}
    for side in study.SIDES:
        prefix = list(private_turns(game["frames"], side, 8))
        sizes, boards, digest = support(side, [(prev, views) for _, prev, views, _ in prefix])
        logged = [game["trace"][ply] for ply, *_ in prefix]
        if sizes != [r["positions"] for r in logged] or any(r["approximateBelief"] for r in logged):
            raise ValueError("Private reconstruction disagrees with release")
        report = dict(supportSha256=digest, sizes=sizes, strategy=logged[-1]["strategy"])
        if side == "white":
            report["moves"] = {move: moving_risk(boards, move) for move in ("d1d3", "e2f4")}
        else:
            outcomes = Counter()
            for board in boards:
                move = board.parse_uci("g6d3")
                if board.piece_type_at(move.to_square) != chess.QUEEN:
                    raise ValueError("Defender did not see the queen")
                gain = counter_gain(board, move)
                outcomes[str(gain) if gain is not None else "kingExposed"] += 1
            report["captureNetAfterBestImmediateReturn"] = dict(outcomes)
        reports[side] = report
    return reports


def register():
    files = [Path(__file__).resolve(), Path(exposure.__file__), Path(archive.__file__),
             Path(ref.__file__), Path(sys.modules[material_gain.__module__].__file__),
             Path(sys.modules[private_turns.__module__].__file__),
             Path(sys.modules[NativeBelief.__module__].__file__), LIBRARY,
             study.PLAN, ROSTER, EXAMPLE]
    roster = study.read(ROSTER)
    paths = {}
    for cohort in ("validation", "test"):
        for name in roster["splits"][cohort]:
            spec = study.ROOT / name
            for f in (spec, spec.with_name("replay.json.gz")):
                key = str(f.relative_to(study.ROOT))
                assert study.digest(f) == roster["pins"][key]
            for f in (spec.with_name("receipt.json"), spec.parents[2] / "protocol.json"):
                paths[str(f.relative_to(study.ROOT))] = study.digest(f)
    study.write(PLAN, dict(id=ID, pins=paths | {str(f.relative_to(study.ROOT)):study.digest(f) for f in files},
        example="Reconstruct each seat independently through move eight of the first White pin game. Report unweighted distinct-board counts and gross material after the best immediate reply anywhere. No empirical probability or exact timed root weights can be inferred.",
        survey="Use all archived validation and test games and both verified frozen v7 seats in the disjoint opening-family roster. Count free non-king, non-pawn captures of an enemy piece at its current square. Identify captures that reveal a previously invisible enemy which can take the capturing piece with net material gain >=3 after charging the original capture and best immediate return anywhere. Restrict deliberate offers to a piece last moved onto the captured square by a free opposing action. Report all possibilities, actual cash-outs, points already earned, colors, forfeits and terminal capture/draw exclusions. Use the referee only after play.",
        decision="Investigate deliberate material offers if in the 47 test games at least three distinct opening families have such a free offer accepted and at least two games with such an opportunity that the beneficiary originally drew or lost. Report the 21 validation games separately. These historical cohorts have been analyzed for other mechanisms. Counts measure opportunities in ordinary v7 play, not the maximum attainable by a challenger." ))


def inspect(path, cohort):
    (spec, frames), receipt = archive.load_panel(path, cohort)
    with gzip.open(path.with_name("replay.json.gz"), "rt") as f:
        game = json.load(f)
    board = ref.FowBoard()
    repetitions = Counter([ref.position_key(board)])
    previous = None
    prefix = len(spec["opening"])
    counts = Counter()
    events = []
    for ply, frame in enumerate(frames[1:], 1):
        actor = board.turn
        move = board.parse_uci(frame["move"])
        eligible = (ply > prefix and board.piece_type_at(move.from_square) not in (chess.KING, chess.PAWN)
                    and board.piece_type_at(move.to_square) is not None and board.is_capture(move))
        if eligible:
            counts["captures"] += 1
            offer = ply > prefix+1 and previous.to_square == move.to_square
            counts["capturesOfJustOfferedPiece"] += offer
            if ply == len(frames)-1:
                counts["noSubsequentReply"] += 1
            else:
                side = "white" if actor else "black"
                threat = exposure.exposure(board, repetitions, move.uci(), actor, frames[ply-1][side])
                if threat:
                    reply = frames[ply+1]["move"]
                    won = (game["result"] == ("0-1" if actor else "1-0"))
                    points = .5 if game["result"] == "1/2-1/2" else float(won)
                    events.append(dict(ply=ply, capturer=side, setup=move.uci(), previous=previous.uci(),
                                       offered=offer, replies=threat, actualReply=reply,
                                       collected=reply in threat, beneficiaryPoints=points))
        board.push(move)
        repetitions[ref.position_key(board)] += 1
        previous = move
    if game.get("failedSide") is None and ref.outcome(board, repetitions) != (game["result"], game["reason"]):
        raise ValueError("Reconstructed ending does not match archive")
    return dict(game=spec["id"],family=spec["opening"][:2], counts=dict(counts), events=events,
                commands=receipt, failedSide=game.get("failedSide"), reason=game["reason"])


def summarize(rows):
    counts = Counter()
    for row in rows:
        counts.update(row["counts"])
    events = [event for row in rows for event in row["events"]]
    offers = [e for e in events if e["offered"]]
    families = {tuple(row["family"]) for row in rows if any(e["offered"] for e in row["events"])}
    room = [row["game"] for row in rows if any(e["offered"] and e["beneficiaryPoints"] < 1 for e in row["events"])]
    return dict(games=len(rows), totals=dict(counts), exposures=len(events), collected=sum(e["collected"] for e in events),
                offered=len(offers), offeredCollected=sum(e["collected"] for e in offers),
                offeredByCapturer=dict(Counter(e["capturer"] for e in offers)), familiesWithOffer=len(families),
                offerGamesWithPointsAvailable=room, forfeits=sum(r["failedSide"] is not None for r in rows),
                qualifies=len(families)>=3 and len(room)>=2)


def main():
    action, = sys.argv[1:]
    if action == "register":
        register()
        return
    plan = study.read(PLAN)
    assert all(study.digest(study.ROOT / k) == v for k, v in plan["pins"].items())
    OUT.mkdir(exist_ok=True)
    if action == "example":
        study.write(OUT / "example.json", dict(protocol=study.digest(PLAN), seats=example()))
    elif action == "survey":
        roster = study.read(ROSTER)
        result = {}
        for cohort in ("validation", "test"):
            rows = []
            for name in roster["splits"][cohort]:
                path = study.ROOT / name
                for f in (path, path.with_name("replay.json.gz")):
                    assert study.digest(f) == roster["pins"][str(f.relative_to(study.ROOT))]
                rows.append(inspect(path, cohort))
            result[cohort] = dict(summary=summarize(rows), games=rows)
        study.write(OUT / "survey.json", dict(protocol=study.digest(PLAN), cohorts=result))
    else:
        raise SystemExit("Use register, example or survey")


if __name__ == "__main__":
    main()
