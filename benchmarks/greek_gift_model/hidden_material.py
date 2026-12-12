"""Test hidden material attacks in matched expert decisions and private search forks."""
from collections import defaultdict
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path
import random
from statistics import mean

from benchmarks.greek_gift_model.concealment_forks import STUDY, grade, load_replay
from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, compute_slot, hash_file, read, save
from referee import FowBoard, observation
import chess

DESIGN = Path(__file__).with_name("hidden_material_protocol.json")
ARMS = ("actual", "native")


def loose_targets(board, attacker):
    defender = not attacker
    visible = observation(board, defender)
    targets = board.occupied_co[defender] & ~(board.kings | board.pawns)
    squares = set()
    for sq in chess.scan_forward(targets):
        if not board.attackers_mask(defender, sq):
            attackers = board.attackers_mask(attacker, sq)
            if any(visible[a] == "?" for a in chess.scan_forward(attackers)):
                squares.add(sq)
    return squares


def inspect(board, uci, old):
    move = board.parse_uci(uci)
    actor = board.turn
    if board.is_capture(move) or move.promotion:
        return False, []
    board.push(move)
    try:
        quiet = (not board.is_attacked_by(actor, board.king(not actor)) and
                 not board.is_attacked_by(not actor, board.king(actor)))
        return quiet, sorted(loose_targets(board, actor) - old) if quiet else []
    finally:
        board.pop()


@lru_cache(maxsize=24000)
def inspect_pair(fen, a, b):
    board = FowBoard(fen)
    before = loose_targets(board, board.turn)
    return inspect(board, a, before), inspect(board, b, before)


def private_proposal(packet):
    moves = [packet["row"][k] for k in ("move", "pairAlternative")]
    assert moves[0] != moves[1]
    roots = packet["weightedSearchRoots"]
    mass = sum(w for _, w in roots)
    assert mass > 0 and all(isfinite(w) and w >= 0 for _, w in roots)
    probability = [0., 0.]
    quiet = 0.
    for fen, weight in roots:
        pair = inspect_pair(fen, *moves)
        quiet += weight * all(q for q, _ in pair) / mass
        for i, (_, targets) in enumerate(pair):
            probability[i] += weight * bool(targets) / mass
    return dict(ply=packet["ply"], moves=moves, pressure=probability, quiet=quiet,
                useAlternative=quiet >= .9 and probability[1]-probability[0] >= .2)


def historical(game, frozen):
    board = FowBoard()
    frames = game["frames"]
    events = {r["ply"]:r for r in frozen["events"]}
    rows = []
    for ply, (before, after) in enumerate(zip(frames, frames[1:])):
        if ply in events:
            item = events[ply]
            assert after["move"] == item["actual"] and before["ply"] == ply
            assert (frozen["side"] == "white") == board.turn
            pair = inspect_pair(board.fen(en_passant="fen"), item["actual"], item["native"])
            assert [q for q, _ in pair] == [item[k+"Metrics"]["quiet"] for k in ARMS]
            if all(q for q, _ in pair):
                row = dict(ply=ply, moves=[item[k] for k in ARMS],
                           targets=[[chess.square_name(s) for s in t] for _, t in pair])
                targets = set(pair[0][1])
                if targets and ply+2 < len(frames):
                    reply = chess.Move.from_uci(frames[ply+2]["move"])
                    # If the opponent castles, its rook also moves.
                    post = board.copy(stack=False)
                    post.push_uci(item["actual"])
                    assert post.turn != board.turn
                    previous = {s:post.piece_at(s) for s in targets}
                    post.push(reply)
                    stayed = {s for s in targets if post.piece_at(s) == previous[s]}
                    row["movedTarget"] = stayed != targets
                    if ply+3 < len(frames):
                        follow = post.parse_uci(frames[ply+3]["move"])
                        row["tookTarget"] = follow.to_square in stayed and post.is_capture(follow)
                rows.append(row)
        board.push(board.parse_uci(after["move"]))
    return dict(id=game["id"], side=frozen["side"], rows=rows)


def style_summary(games):
    sides = defaultdict(list)
    all_rows = [r for g in games for r in g["rows"]]
    for g in games:
        rows = g["rows"]
        diff = sum(bool(r["targets"][0])-bool(r["targets"][1]) for r in rows)
        sides[g["side"]].append((diff,len(rows)))
    assert len(sides["white"]) == len(sides["black"]) == 40
    def gain(sample):
        return sum(d for d, _ in sample) / sum(n for _, n in sample)
    rng = random.Random(2472500102)
    draws = sorted(gain(rng.choices(sides["white"],k=40)+rng.choices(sides["black"],k=40)) for _ in range(4000))
    return dict(turns=len(all_rows), historical=sum(bool(r["targets"][0]) for r in all_rows),
                native=sum(bool(r["targets"][1]) for r in all_rows), gain=gain(sides["white"]+sides["black"]),
                interval=[draws[99],draws[3899]],
                moved=sum(r.get("movedTarget",False) for r in all_rows), replies=sum("movedTarget" in r for r in all_rows),
                captured=sum(r.get("tookTarget",False) for r in all_rows), nextMoves=sum("tookTarget" in r for r in all_rows))


def fork_summary(rows):
    families = defaultdict(list)
    changed = [r for r in rows if r["useAlternative"]]
    for r in rows:
        families[r["opening"]].append((r["points"][1]-r["points"][0])/4 if r["useAlternative"] else 0.)
    effects = [mean(group) for group in families.values()]
    rng = random.Random(2472500103)
    samples = sorted(mean(rng.choices(effects,k=len(effects))) for _ in range(4000))
    return dict(decisions=len(rows), families=len(effects), changes=len(changed),
                changedFamilies=len({r["opening"] for r in changed}), gain=mean(effects),
                interval=[samples[99],samples[3899]], changedPoints=[sum(r["points"][i] for r in changed) for i in (0,1)])


def main():
    paths = sorted((STUDY/"pilot").glob("*/decision.json"))
    assert len(paths) == 186
    sealed = OUT/"hidden-material-proposals.json"
    save(sealed, {p.parent.name:private_proposal(read(p)) for p in paths})
    proposals = read(sealed)
    evaluation = {r["id"]:r["key"] for r in read(STUDY/"sealed-choices.json")}
    assert len(evaluation) == 78
    forks = {"evaluation":[], "earlier":[]}
    for p in paths:
        folder = p.parent
        opening = read(folder/"enrollment.json")["opening"]
        if folder.name in evaluation:
            assert evaluation[folder.name] == opening
        row = grade(folder,proposals[folder.name],opening)
        prefix = load_replay(folder/"prefix.json.gz")["frames"]
        board = FowBoard()
        for f in prefix[1:]:
            board.push(board.parse_uci(f["move"]))
        pair = inspect_pair(board.fen(en_passant="fen"), *row["moves"])
        row["actualTargets"] = [[chess.square_name(sq) for sq in t] for _, t in pair]
        del row["actualHidden"]
        forks["evaluation" if folder.name in evaluation else "earlier"].append(row)
    assert {r["opening"] for r in forks["evaluation"]}.isdisjoint(r["opening"] for r in forks["earlier"])
    fork_scores = {k:fork_summary(v) for k,v in forks.items()}
    refs = {r["id"]:r for r in read(OUT/"v30-hidden-checks.json")["games"]}
    source = OUT/"private-scouting.json"
    human = {}
    for panel, archived in read(source)["panels"].items():
        games = []
        for g in archived["games"]:
            path = DATA/"replays"/(g["id"]+".json")
            assert hash_file(path) == refs[g["id"]]["sha256"]
            games.append(historical(read(path),g))
        assert len(games) == len({g["id"] for g in games}) == 80
        human[panel] = games
    style = {k:style_summary(v) for k,v in human.items()}
    greek, field = style["Greek Gift v30"], style["Top-30 opposing seats"]
    f = fork_scores["evaluation"]
    passed = greek["gain"] >= .02 and greek["interval"][0] > 0 and field["gain"] > 0
    passed &= f["changedFamilies"] >= 6 and f["gain"] >= .03 and f["interval"][0] > 0
    result = dict(style=style, forks=fork_scores, advance=passed)
    save(OUT/"hidden-material-results.json",dict(protocol=hash_file(DESIGN), implementation=hash_file(Path(__file__)),
            proposals=hash_file(sealed), history=hash_file(source), games=human, branches=forks, **result))
    print(json.dumps(result,indent=2))


if __name__ == "__main__":
    with compute_slot("Evaluate hidden pressure on material against expert actions and paired outcomes"):
        main()
