"""Compare the first immediately losing decision on identical private histories."""
from collections import Counter
import json
from pathlib import Path
import random

from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, ROOT, compute_slot, hash_file, read, save
from referee import FowBoard, fow_moves, observation, outcome, position_key

DESIGN = Path(__file__).with_name("first_king_loss_protocol.json")


def grade_move(board, move, view, repetitions):
    actor = board.turn
    king = board.king(actor)
    threatened = board.is_attacked_by(not actor, king)
    board.push(move)
    key = position_key(board)
    repetitions[key] += 1
    try:
        if board.king(not actor) is None:
            return dict(end="win", reason="King captured")
        terminal = outcome(board, repetitions)
        if terminal is None:
            return dict(end="continues")
        result, reason = terminal
        if reason != "King capturable":
            return dict(end="draw" if result == "1/2-1/2" else "win", reason=reason)
        attackers = list(board.attackers(not actor, board.king(actor)))
        assert attackers
        kind = "already attacked" if threatened else "king stepped into danger" if move.from_square==king else "opened line"
        return dict(end="loss", reason=reason, mechanism=kind, allAttackersHidden=all(view[s]=="?" for s in attackers))
    finally:
        repetitions[key] -= 1
        board.pop()


def review(ref, study, wire):
    gid = ref["id"]
    path = DATA/"replays"/(gid+".json")
    assert hash_file(path) == ref["sha256"]
    game = read(path)
    side = wire["side"]
    folder = study/"histories"/gid
    p = folder/"native.jsonl"
    native = [json.loads(line) for line in p.read_text().splitlines()]
    accepted = read(folder/"accepted.json")
    assert read(folder/"worker/execution.json")["returncode"] == 0
    assert len(wire["turns"]) == len(native) == len(accepted)
    board = FowBoard()
    repetitions = Counter({position_key(board): 1})
    panel = {label:dict(turns=0, skipped=0, difference=0) for label in ("search","all")}
    for ply, frame in enumerate(game["frames"][1:]):
        historical = board.parse_uci(frame["move"])
        if board.turn == (side == "white"):
            i = ply//2
            row = native[i]
            actor_view = game["frames"][ply][side]
            turn = wire["turns"][i]
            assert actor_view == turn["views"][-1] == observation(board,board.turn)
            assert turn["committed"] == historical.uci() and turn["ply"] == accepted[i]["ply"] == ply
            assert row["decision"] == i+1 and accepted[i]["move"] == row["move"] and abs(turn["clock"]-row["bank"]) < 1e-4
            proposal = board.parse_uci(row["move"])
            legal = fow_moves(board)
            assert proposal in legal and historical in legal
            a = grade_move(board,historical,actor_view,repetitions)
            b = a if proposal==historical else grade_move(board,proposal,actor_view,repetitions)
            for label, ledger in panel.items():
                if "stop" in ledger:
                    continue
                if label=="search" and row["decisionSource"]!="search":
                    ledger["skipped"] += 1
                    # Even an excluded decision can terminate either trajectory.
                    if a["end"] != "continues" or b["end"] != "continues":
                        ledger["stop"]="unscored decision ended a branch"
                    continue
                ledger["turns"] += 1
                if a["end"]=="continues" and b["end"]=="continues":
                    continue
                ledger.update(stop="terminal move", difference=int(b["end"]=="loss")-int(a["end"]=="loss"),
                              ply=ply, clock=row["bank"], hist=historical.uci(), native=row["move"],
                              histResult=a,nativeResult=b,source=row["decisionSource"])
        board.push(historical)
        repetitions[position_key(board)] += 1
        if all("stop" in ledger for ledger in panel.values()):
            break
    return dict(id=gid, side=side, team=game[side], opponent=game["white" if side=="black" else "black"],
                source=hash_file(p), replay=ref["sha256"], panel=panel)


def describe(games,label):
    by_color = [[g["panel"][label]["difference"] for g in games if g["side"]==side] for side in ("white","black")]
    assert [len(v) for v in by_color] == [40,40]
    differences=by_color[0]+by_color[1]
    rng=random.Random(2473511220)
    draws=sorted(sum(sum(rng.choices(vals,k=40)) for vals in by_color)/80 for _ in range(5000))
    return dict(games=80, historicalAvoids=differences.count(1), v7Avoids=differences.count(-1),
                difference=sum(differences), perGame95=[draws[124],draws[4874]],
                opposingTeams=sorted({g["opponent"] for g in games if g["panel"][label]["difference"]==1}),
                sourcesExcluded=sum(g["panel"][label]["skipped"] for g in games),
                censoredAtSkippedTurn=sum(g["panel"][label].get("stop")=="unscored decision ended a branch" for g in games))


def main():
    dest=OUT/"first-king-loss"
    dest.mkdir(exist_ok=False)
    save(dest/"protocol.json",read(DESIGN))
    refs=read(OUT/"v30-hidden-checks.json")["games"]
    assert len(refs)==len({r["id"] for r in refs})==80
    report={}
    for panel, path in read(DESIGN.with_name("private_scouting_protocol.json"))["panels"].items():
        study=ROOT/path
        wire_path=ROOT/read(study/"protocol.json")["wire"]
        wire=read(wire_path)
        games=[review(ref,study,wire[ref["id"]]) for ref in refs]
        assert all((g["team"]=="Greek Gift")==(panel=="Greek Gift v30") for g in games)
        report[panel]={s:describe(games,s) for s in ("search","all")}
        save(dest/(panel.split()[0]+"-games.json"),dict(wire=hash_file(wire_path),games=games))
    a=report["Greek Gift v30"]
    gate=(a["search"]["difference"]>=5 and len(a["search"]["opposingTeams"])>=3 and
          a["search"]["perGame95"][0]>0 and a["all"]["difference"]>0)
    save(dest/"result.json",dict(summaries=report,qualified=gate,code=hash_file(Path(__file__)),design=hash_file(DESIGN)))


if __name__=="__main__":
    with compute_slot("Grade the first king loss on matched v30 histories"):
        main()
