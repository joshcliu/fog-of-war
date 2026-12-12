"""Recalculate opening verification coverage, legal alternatives and clock headroom."""
from collections import Counter
import gzip
import json
from statistics import median

from benchmarks.v7_opening_clocks.verified_reply_study import DESIGN, OUT, ROOT
from benchmarks.greek_gift_model.prepare_defense import compute_slot, hash_file, read, save
from referee import FowBoard, fow_moves, make_frame


def audit():
    design, reported, pins = read(DESIGN), read(OUT/"result.json"), read(OUT/"build.json")
    assert design==read(OUT/"protocol.json") and hash_file(DESIGN)==pins["protocol"]
    assert hash_file(OUT/"probe")==pins["binary"] and hash_file(OUT/"pristine")==pins["inputs"]["pristine"]
    assert all(hash_file(OUT/"sources"/f)==h for f,h in pins["sources"].items())
    roster=read(OUT/"roster.json")
    assert len(set(tuple(s) for s in roster))==24
    tallies={name:Counter() for name in ("previous","freshOnly","verified")}
    verified=[]
    same_view=0
    for seed,side,rival,mode in roster:
        d=OUT/"games"/f"{mode}-{rival}-{seed}-{side}"
        with gzip.open(d/"replay.json.gz","rt") as f:g=json.load(f)
        assert g["id"] == d.name and not g.get("failedSide")
        assert g["timeControl"]==dict(baseSeconds=180,incrementSeconds=2)
        rows=[json.loads(l) for l in (d/"focal.jsonl").read_text().splitlines()]
        seat=int(side=="black")
        assert len(rows)==len(g["frames"][seat+1::2])
        board=FowBoard()
        for ply,frame in enumerate(g["frames"][:-1]):
            replayed=make_frame(board,frame["clocks"],frame["move"])
            assert all(replayed[k]==frame[k] for k in ("white","black","board","ply"))
            played=g["frames"][ply+1]["move"]
            if ply%2==seat and ply//2>=2:
                row=rows[ply//2]
                assert row["decisionSource"]=="search" and played==row["move"]
                assert abs(frame["clocks"][seat]-row["bank"])<.0001
                plan=row.get("priorChoice")
                unchanged=g["frames"][ply-1][side]==frame[side]
                same_view+=unchanged
                previous=plan if unchanged and row.get("priorUnique") and row.get("priorUpdates",0)>0 else None
                now=row.get("verifySecond")
                fresh=now if now and row.get("verifyFirst")==now else None
                pick=previous if previous==fresh else None
                assert row["verifyAccepted"]==bool(pick)
                assert row["verifySpent"]==row["verifyEarned"]==row["verifyBalance"]==0 and not row["verifyShortened"]
                legal={m.uci() for m in fow_moves(board)}
                def outcome(action):
                    mv=board.parse_uci(action)
                    win=board.king(not board.turn)==mv.to_square
                    board.push(mv)
                    own_king=board.king(not board.turn)
                    loss=any(m.to_square==own_king for m in fow_moves(board)) and not win
                    board.pop()
                    return win,loss
                orig=outcome(played)
                for rule,action in (("previous",previous),("freshOnly",fresh),("verified",pick)):
                    if action:
                        assert action in legal
                        win,loss=outcome(action)
                        tallies[rule].update(dict(decisions=1,agrees=int(action==played),missedWin=int(orig[0] and not win),
                                                  newLoss=int(loss and not orig[1])))
                if pick:
                    time=row["verifyTime"]
                    assert .40<=time<.50
                    left=row["searchSeconds"]-row["constructionSeconds"]-time
                    verified.append(dict(game=d.name,turn=ply//2+1,choice=pick,headroom=left))
            board.push(board.parse_uci(played))
    for name,counts in tallies.items():
        assert all(reported["report"][name][k]==v for k,v in counts.items())
    assert len({r["game"] for r in verified})==reported["report"]["verified"]["games"]
    assert median(r["headroom"] for r in verified)==reported["medianRemaining"]
    report=dict(counts=tallies,eligibleUnchanged=same_view,verified=verified,
                medianHeadroom=reported["medianRemaining"],perGamePotentialSeconds=sum(r["headroom"] for r in verified)/24,
                coverageOfOpeningDecisions=len(verified)/reported["normal"])
    save(OUT/"independent-audit.json",report)
    print(report["eligibleUnchanged"],report["perGamePotentialSeconds"])


if __name__=="__main__":
    with compute_slot("Audit all private reply checks against both raw referee views"):
        audit()
