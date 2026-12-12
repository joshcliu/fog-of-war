"""Can a short memory explain the first divergent king losses on matched private histories?"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_compiled_view.terminal_audit import certified_attackers, referee

PANEL=ROOT/"results/greek-gift-opening-book-2026-11-21-v1/first-king-loss"
ARCHIVE=ROOT/"data/public-top30-greek-gift-month-2026-11-21-v1/replays"


def inspect(g):
    event=g["panel"]["search"]
    frame=event["ply"]
    assert event["difference"] in (-1,1)
    path=ARCHIVE/(g["id"]+".json")
    raw=path.read_bytes()
    assert sha256(raw).hexdigest()==g["replay"]
    frames=json.loads(raw)["frames"]
    side=g["side"]
    white=side=="white"
    board=referee.FowBoard()
    # The standard start is common knowledge. Overwrite every sighting, including empties.
    last=list(frames[0]["board"])
    when=[0]*64
    enemy_turns=0
    for i,f in enumerate(frames[:frame+1]):
        if i:
            if board.turn!=white:
                enemy_turns+=1
            board.push_uci(f["move"])
        for s,unit in enumerate(f[side]):
            if unit!='?':
                last[s]=unit
                when[s]=enemy_turns
    view=frames[frame][side]
    assert board.turn==white and referee.observation(board,white)==view
    loser="native" if event["difference"]==1 else "hist"
    other="hist" if loser=="native" else "native"
    legal={m.uci():m for m in referee.fow_moves(board)}
    bad,good=legal[event[loser]],legal[event[other]]
    board.push(bad)
    truth=set(board.attackers(not white,board.king(white)))
    board.pop()
    assert truth and all(view[s]=='?' for s in truth)==event[loser+"Result"]["allAttackersHidden"]
    board.push(good)
    # A terminal draw in the other branch is also a survived immediate king attack.
    assert not board.is_attacked_by(not white,board.king(white))
    board.pop()
    matching=[enemy_turns-when[s] for s in truth if last[s]==board.piece_at(s).symbol()]
    both={}
    for horizon in (0,1,2,4):
        # horizon 0 is the current view. Past squares supply possible enemy pieces only.
        # Hidden empty squares still block a slider certificate. Each cue is hypothetical.
        remembered=list(view)
        if horizon:
            for s,unit in enumerate(last):
                if remembered[s]=='?' and unit not in '?-' and unit.isupper()!=white and enemy_turns-when[s]<=horizon:
                    remembered[s]=unit
        # Actual legal moves can reveal an EP capture or a slider path as empty; project using
        # the current view, not stale occupancy. All move destinations are currently visible.
        assert view[good.to_square]!='?' and view[bad.to_square]!='?'
        assert ''.join(remembered)[bad.from_square]==view[bad.from_square]
        risky=set(certified_attackers(''.join(remembered),bad))
        safe=set(certified_attackers(''.join(remembered),good))
        both[str(horizon)]=dict(risky=bool(risky),actualAttacker=bool(risky&truth),surviving=bool(safe))
    return dict(game=g["id"],side=side,ply=frame,loser=loser,bad=bad.uci(),surviving=good.uci(),
                youngestMatchingSighting=min(matching,default=None),mechanism=event[loser+"Result"]["mechanism"],
                cues=both,clock=event["clock"])


def main():
    report={}
    for panel in ("Greek","Top-30"):
        source=json.loads((PANEL/(panel+"-games.json")).read_bytes())
        rows=[inspect(g) for g in source["games"] if g["panel"]["search"]["difference"]]
        parts={}
        for loser in ("native","hist"):
            sub=[r for r in rows if r["loser"]==loser]
            ages=[r["youngestMatchingSighting"] for r in sub if r["youngestMatchingSighting"] is not None]
            thresholds={}
            for h in ("0","1","2","4"):
                cues=[r["cues"][h] for r in sub]
                thresholds[h]=dict(trueAttacker=sum(c["actualAttacker"] for c in cues),
                    riskyOnly=sum(c["risky"] and not c["surviving"] for c in cues),
                    survivingOnly=sum(c["surviving"] and not c["risky"] for c in cues),
                    both=sum(c["surviving"] and c["risky"] for c in cues))
            parts[loser]=dict(games=len(sub),lastSquareStillMatches=len(ages),withinTwoEnemyMoves=sum(a<=2 for a in ages),thresholds=thresholds)
        report[panel]=dict(cases=rows,summary=parts)
    target=PANEL/"private-last-seen-attackers.json"
    if target.exists():
        assert json.loads(target.read_text())==report
    else:
        with target.open("x") as f:
            json.dump(report,f,indent=2)
    print(json.dumps({k:v["summary"] for k,v in report.items()}))


if __name__=="__main__":
    main()
