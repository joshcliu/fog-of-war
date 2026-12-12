"""Check whether a third legal move leaves fewer defenses than both attacks in a pair."""
from collections import Counter
from pathlib import Path
import json
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from benchmarks.compute_slot import compute_slot
from benchmarks.position_leverage.hidden_defenses import offers
from benchmarks.submission_composition.study import read, save, sha


def responses(fen, choices):
    board = FowBoard(fen)
    actor = board.turn
    rows = {}
    for choice in choices:
        board.push_uci(choice)
        opp = board.turn
        if board.king(opp) is not None and not board.is_attacked_by(opp,board.king(actor)):
            view = observation(board,opp)
            menu = fow_moves(board)
            safe = set()
            for reply in menu:
                board.push(reply)
                if board.king(actor) is None or not board.is_attacked_by(actor,board.king(opp)):
                    safe.add(reply.uci())
                board.pop()
            rows[choice] = (frozenset(m.uci() for m in menu),safe,view)
        board.pop()
    return rows


def compare(worlds, choice, pair):
    if any(any(a not in w for a in (choice,*pair)) for w in worlds):
        return None
    for arm in pair:
        if not all(w[choice][0]==w[arm][0] and w[choice][1]<=w[arm][1] for w in worlds):
            return None
        if not any(w[choice][1]<w[arm][1] for w in worlds):
            return None
    return dict(identicalDefenderInputs=sum(w[choice][2]==w[pair[0]][2]==w[pair[1]][2] for w in worlds),
                worlds=len(worlds),safeCounts={m:[len(w[m][1]) for w in worlds] for m in (choice,*pair)})


def main(plan):
    target = ROOT/plan["output"]
    target.mkdir(exist_ok=False)
    save(target/"plan.json",plan)
    for f,v in plan["hashes"].items():
        assert sha(ROOT/f)==v,f
    decisions=[]
    for item in plan["positions"]:
        d=ROOT/item["folder"]
        row=next(r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines()) if r["ply"]==item["ply"])
        row["move"]=item["native"]
        opts=offers(row)
        pair=item["pair"]
        assert set(pair)<=set(opts)
        worlds=[responses(f,opts) for f in sorted(set(row["roots"]))]
        preferred=row["move"] if row["move"] in pair else min(pair,key=lambda m:(-row["kingGuard"]["values"][m],m))
        alts=sorted((m for m in opts if m not in pair and row["kingGuard"]["values"][m]>=row["kingGuard"]["values"][preferred]),
                    key=lambda m:(-row["kingGuard"]["values"][m],m))
        selected=None
        for option in alts:
            check=compare(worlds,option,pair)
            if check:
                selected=dict(move=option,**check)
                break
        decisions.append(dict(**item,preferred=preferred,selected=selected))
    save(target/"private-decisions.json",decisions)
    factual=[]
    for r in decisions:
        if r["selected"] is None:
            continue
        board=FowBoard()
        for frame in read(ROOT/r["folder"]/"replay.json")["frames"][1:r["ply"]+1]:
            board.push_uci(frame["move"])
        arm=r["selected"]["move"]
        table=responses(board.fen(en_passant="fen"),[*r["pair"],arm])
        fact=compare([table],arm,r["pair"])
        factual.append(dict(game=r["game"],move=arm,comparison=fact,development=r["development"]))
    valid=[r for r in decisions if not r["development"]]
    counts=Counter(r["cohort"] for r in valid if r["selected"])
    passed=len(counts)>=2 and sum(counts.values())>=4 and all(r["comparison"] for r in factual if not r["development"])
    result=dict(development=1,heldOut=len(valid),proposed=sum(counts.values()),byCohort=counts,
                confirmedOnFactual=sum(bool(r["comparison"]) for r in factual if not r["development"]),
                passedOpportunity=passed,strengthMeasured=False,factual=factual)
    save(target/"result.json",result)
    print({k:v for k,v in result.items() if k!="factual"})


if __name__=="__main__":
    with compute_slot("test whether stronger single attacks are being excluded by the paired-offer rule"):
        main(read(Path(sys.argv[1])))
