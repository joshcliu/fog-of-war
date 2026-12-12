"""Test whether experts activate more pieces on quiet moves and grade private alternatives."""
from collections import defaultdict
from functools import lru_cache
import json
from math import isfinite
from pathlib import Path
import random

from benchmarks.greek_gift_model.concealment_forks import STUDY, grade
from benchmarks.greek_gift_model.hidden_material import fork_summary
from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, compute_slot, hash_file, read, save
from referee import FowBoard
import chess

DESIGN = Path(__file__).with_name("piece_activity_protocol.json")


def flexible(board, actor):
    territory = chess.BB_ALL ^ ((chess.BB_RANK_1 | chess.BB_RANK_2) if actor else
                                (chess.BB_RANK_7 | chess.BB_RANK_8))
    empty = ~board.occupied & territory
    men = board.occupied_co[actor] & ~(board.kings | board.pawns)
    return [chess.square_name(sq) for sq in chess.scan_forward(men)
            if chess.popcount(board.attacks_mask(sq) & empty) >= 3]


@lru_cache(maxsize=16000)
def evaluate(fen, actions):
    board = FowBoard(fen)
    actor = board.turn
    options = []
    for text in actions:
        move = board.parse_uci(text)
        quiet = not (board.is_capture(move) or move.promotion)
        board.push(move)
        target, own = board.king(not actor), board.king(actor)
        quiet = (quiet and target is not None and own is not None and
                 not board.is_attacked_by(actor,target) and not board.is_attacked_by(not actor,own))
        options.append((quiet,flexible(board,actor) if quiet else []))
        board.pop()
    return options


def propose(packet):
    moves = tuple(packet["row"][k] for k in ("move","pairAlternative"))
    ply = packet["ply"]
    result = dict(moves=moves,ply=ply,useAlternative=False,quietMass=None,expectedGain=None)
    if not 7 <= ply//2+1 <= 20:
        return result
    roots = packet["weightedSearchRoots"]
    mass = sum(w for _,w in roots)
    assert mass>0 and all(isfinite(w) and w>=0 for _,w in roots)
    good = gain = 0.
    for fen, weight in roots:
        a,b = evaluate(fen,moves)
        if a[0] and b[0]:
            good += weight
            gain += weight*(len(b[1])-len(a[1]))
    result.update(quietMass=good/mass, expectedGain=gain/mass, useAlternative=good/mass>=.90 and gain/mass>=.75)
    return result


def position_panel(game, shadow):
    events = {r["ply"]:r for r in shadow["events"] if 7<=r["ply"]//2+1<=20}
    board = FowBoard()
    rows = []
    for ply,frame in enumerate(game["frames"][1:]):
        move = board.parse_uci(frame["move"])
        if ply in events:
            e = events[ply]
            actions = (e["actual"],e["native"])
            assert actions[0]==move.uci() and board.turn==(shadow["side"]=="white")
            pair = evaluate(board.fen(en_passant="fen"),actions)
            assert [x[0] for x in pair]==[e[k+"Metrics"]["quiet"] for k in ("actual","native")]
            if all(x[0] for x in pair):
                rows.append(dict(ply=ply,moves=actions,active=[x[1] for x in pair]))
        board.push(move)
    return dict(id=game["id"],side=shadow["side"],rows=rows)


def describe(games):
    clusters=defaultdict(list)
    better=worse=equal=0
    for game in games:
        deltas=[len(r["active"][0])-len(r["active"][1]) for r in game["rows"]]
        clusters[game["side"]].append((sum(deltas),len(deltas)))
        better+=sum(d>0 for d in deltas)
        worse+=sum(d<0 for d in deltas)
        equal+=deltas.count(0)
    def gain(sample):
        return sum(x for x,_ in sample)/sum(n for _,n in sample)
    rng=random.Random(2473410318)
    assert len(clusters["white"])==len(clusters["black"])==40
    samples=sorted(gain(rng.choices(clusters["white"],k=40)+rng.choices(clusters["black"],k=40)) for _ in range(4000))
    return dict(decisions=better+worse+equal,more=better,fewer=worse,tied=equal,
                meanDifference=gain(clusters["white"]+clusters["black"]),interval=[samples[99],samples[3899]])


def main():
    dest=OUT/"piece-activity"
    dest.mkdir(exist_ok=False)
    save(dest/"protocol.json",read(DESIGN))
    paths=sorted((STUDY/"pilot").glob("*/decision.json"))
    assert len(paths)==186
    sealed=dest/"private-proposals.json"
    save(sealed,{p.parent.name:propose(read(p)) for p in paths})
    choices=read(sealed)
    held_out={r["id"]:r["key"] for r in read(STUDY/"sealed-choices.json")}
    assert len(held_out)==78
    groups={"evaluation":[],"earlier":[]}
    for path in paths:
        folder=path.parent
        opening=read(folder/"enrollment.json")["opening"]
        assert held_out.get(folder.name,opening)==opening
        groups["evaluation" if folder.name in held_out else "earlier"].append(grade(folder,choices[folder.name],opening))
    assert {r["opening"] for r in groups["evaluation"]}.isdisjoint(r["opening"] for r in groups["earlier"])
    forks={k:fork_summary(v) for k,v in groups.items()}
    save(dest/"terminal-forks.json",groups)
    source=OUT/"private-scouting.json"
    refs={g["id"]:g for g in read(OUT/"v30-hidden-checks.json")["games"]}
    panels={}
    for label,data in read(source)["panels"].items():
        games=[]
        for g in data["games"]:
            path=DATA/"replays"/(g["id"]+".json")
            assert hash_file(path)==refs[g["id"]]["sha256"]
            games.append(position_panel(read(path),g))
        assert len({g["id"] for g in games})==80
        panels[label]=games
    style={k:describe(v) for k,v in panels.items()}
    greek=style["Greek Gift v30"]
    field=style["Top-30 opposing seats"]
    transfer=forks["evaluation"]
    advance=(greek["meanDifference"]>=.10 and greek["interval"][0]>0 and field["meanDifference"]>0 and
             transfer["changedFamilies"]>=6 and transfer["gain"]>=.03 and transfer["interval"][0]>0)
    save(dest/"decisions.json",panels)
    summary=dict(style=style,forks=forks,advance=advance,source=hash_file(source),protocol=hash_file(DESIGN),
                 implementation=hash_file(Path(__file__)),privateProposals=hash_file(sealed))
    save(dest/"result.json",summary)
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    with compute_slot("Compare how many pieces experts mobilize and grade real private move alternatives"):
        main()
