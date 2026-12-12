"""Measure which profitable, visible captures players actually choose on matched histories."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import json
import random
from statistics import mean

import chess

from benchmarks.greek_gift_model.concealment_forks import STUDY, grade, load_replay
from benchmarks.greek_gift_model.next_belief_work import sample
from benchmarks.greek_gift_model.prepare_defense import DATA, OUT, compute_slot, hash_file, read, save
from referee import FowBoard, fow_moves, observation

DESIGN = Path(__file__).with_name("capture_exchange_protocol.json")
VALUES = (0, 1, 3, 3, 5, 9, 0)


def captured_value(board, move):
    piece = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
    assert piece != chess.KING
    return VALUES[piece or 0] + (VALUES[move.promotion] - 1 if move.promotion else 0)


def recapture(board, target):
    if board.piece_type_at(target) == chess.KING:
        return 0
    actor = board.turn
    best = 0
    for move in board.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[target]):
        if not board.is_capture(move):
            continue
        value = captured_value(board, move)
        board.push(move)
        if not board.is_attacked_by(board.turn, board.king(actor)):
            best = max(best, value - recapture(board, target))
        board.pop()
    return best


def metrics(board, move):
    actor = board.turn
    victim = board.is_capture(move)
    winning = board.piece_type_at(move.to_square)==chess.KING
    gain = captured_value(board,move) if victim and not winning else 0
    board.push(move)
    danger = not winning and board.is_attacked_by(board.turn, board.king(actor))
    attacks = winning or board.is_attacked_by(actor,board.king(board.turn))
    eligible = victim and not move.promotion and not winning and not danger
    exchange = gain - recapture(board, move.to_square) if victim and not winning and not danger else 0
    board.pop()
    return eligible, exchange, attacks, danger


@lru_cache(maxsize=8192)
def pair_values(fen, moves):
    b = FowBoard(fen)
    return tuple(metrics(b,b.parse_uci(a)) for a in moves)


def propose(packet, gid):
    acts = tuple(packet["row"][k] for k in ("move","pairAlternative"))
    roots = sample(packet["weightedSearchRoots"],gid)
    score = [0.,0.]
    mass = threat = danger = 0.
    for fen, weight in roots:
        native, alt = pair_values(fen,acts)
        score[0] += weight*native[1]
        score[1] += weight*alt[1]
        mass += weight*(alt[0] and alt[1]>=2)
        threat += weight*native[2]
        danger += weight*alt[3]
    use = mass >= .8 and score[1]-score[0]>=2 and threat<.1 and danger==0
    return dict(moves=list(acts), ply=packet["ply"], exchange=score, gainMass=mass, nativeThreat=threat,
                altDanger=danger, useAlternative=use)


def style_game(game, manifest):
    b=FowBoard()
    rows=[]
    events={r["ply"]:r for r in manifest["events"]}
    side=manifest["side"]
    for idx,(frame,after) in enumerate(zip(game["frames"],game["frames"][1:])):
        if entry:=events.get(idx):
            assert frame["ply"]==idx and (side=="white")==b.turn and entry["actual"]==after["move"]
            view=observation(b,b.turn)
            assert view==frame[side]
            good={}
            quiet=False
            for move in fow_moves(b):
                if b.is_capture(move):
                    eligible,value,_,_=metrics(b,move)
                    if eligible and value>=2:
                        assert b.is_en_passant(move) or view[move.to_square] not in ("?","-")
                        good[move.uci()]=value
                elif not quiet and not move.promotion:
                    quiet=not metrics(b,move)[3]
            if good and quiet:
                rows.append(dict(ply=idx, actual=entry["actual"], native=entry["native"], good=good,
                                 trace=entry["searchSource"]))
        b.push(b.parse_uci(after["move"]))
    return dict(id=game["id"],side=side,team=game[side],result=game["result"],events=rows)


def style_score(games):
    grouped=defaultdict(list)
    counts=Counter()
    for g in games:
        n=a=b=0
        for r in g["events"]:
            n+=1
            a+=r["actual"] in r["good"]
            b+=r["native"] in r["good"]
            counts["expertOnly"]+=r["actual"] in r["good"] and r["native"] not in r["good"]
            counts["nativeOnly"]+=r["native"] in r["good"] and r["actual"] not in r["good"]
        grouped[g["side"]].append((n,a-b))
        counts.update(turns=n,expert=a,native=b)
    def gain(rows):
        n=sum(k for k,_ in rows)
        return sum(v for _,v in rows)/n if n else 0.
    rng=random.Random(2472970025)
    assert all(len(grouped[s])==40 for s in ("white","black"))
    boot=sorted(gain(rng.choices(grouped["white"],k=40)+rng.choices(grouped["black"],k=40)) for _ in range(4000))
    return dict(counts, gain=gain(grouped["white"]+grouped["black"]),interval=[boot[99],boot[3899]],
                byColor={k:gain(v) for k,v in grouped.items()})


def fork_score(rows):
    families=defaultdict(list)
    changed=[r for r in rows if r["useAlternative"]]
    for r in rows:
        a,b=r["points"]
        families[r["opening"]].append((b-a)/4 if r["useAlternative"] else 0)
    means=[mean(v) for v in families.values()]
    rng=random.Random(2472970025)
    boot=sorted(mean(rng.choices(means,k=len(means))) for _ in range(4000))
    return dict(total=len(rows),changed=len(changed),families=len({r["opening"] for r in changed}),
                gain=mean(means),interval=[boot[99],boot[3899]],newLoss=sum(r["newLoss"] for r in changed),
                points=[sum(r["points"][i] for r in changed) for i in (0,1)])


def run():
    out=OUT/"capture-exchanges"
    out.mkdir(exist_ok=False)
    paths=sorted((STUDY/"pilot").glob("*/decision.json"))
    assert len(paths)==186
    predictions={p.parent.name:propose(read(p),p.parent.name) for p in paths}
    sealed=out/"sealed.json"
    save(sealed,predictions)
    splits={r["id"]:r["key"] for r in read(STUDY/"sealed-choices.json")}
    panel={"evaluation":[],"earlier":[]}
    for p in paths:
        d=p.parent
        pred=predictions[d.name]
        opening=read(d/"enrollment.json")["opening"]
        row=grade(d,pred,opening)
        board=FowBoard()
        for frame in load_replay(d/"prefix.json.gz")["frames"][1:]:
            board.push(board.parse_uci(frame["move"]))
        a,b=[metrics(board,board.parse_uci(m)) for m in row["moves"]]
        row.update(trueExchange=[a[1],b[1]],newLoss=b[3] and not a[3])
        k="evaluation" if d.name in splits else "earlier"
        if k=="evaluation":
            assert splits[d.name]==opening
        panel[k].append(row)
    assert len(panel["evaluation"])==78 and len(panel["earlier"])==108
    assert {r["opening"] for r in panel["earlier"]}.isdisjoint(r["opening"] for r in panel["evaluation"])
    fs={k:fork_score(v) for k,v in panel.items()}
    save(out/"forks.json",panel)
    logged=read(OUT/"private-scouting.json")
    refs={r["id"]:r["sha256"] for r in read(OUT/"v30-hidden-checks.json")["games"]}
    history={}
    for name,p in logged["panels"].items():
        games=[]
        for g in p["games"]:
            path=DATA/"replays"/(g["id"]+".json")
            assert hash_file(path)==refs[g["id"]]
            games.append(style_game(read(path),g))
        history[name]=games
    style={k:style_score(v) for k,v in history.items()}
    save(out/"historical.json",history)
    g,f=style["Greek Gift v30"],style["Top-30 opposing seats"]
    c=fs["evaluation"]
    eligible=min(g["turns"],f["turns"])>=40 and g["gain"]>=.05 and g["interval"][0]>0 and f["gain"]>=0
    clinical=c["families"]>=6 and c["gain"]>=.03 and c["interval"][0]>0 and c["newLoss"]==0
    result=dict(style=style,forks=fs,advance=bool(eligible and clinical),stylePassed=eligible,forkPassed=clinical,
                protocol=hash_file(DESIGN),source=hash_file(Path(__file__)),sealed=hash_file(sealed),
                forksHash=hash_file(out/"forks.json"),historical=hash_file(out/"historical.json"))
    save(out/"result.json",result)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    with compute_slot("Compare profitable captures on Greek Gift and Fogitos histories and matched continuations"):
        run()
