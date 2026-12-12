"""Audit game routes in the fixed Black-side mentor sample; referee data is postgame only."""
from collections import Counter
from pathlib import Path
from statistics import median
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock.study import save, sha
from benchmarks.rc1_paired_replies.review import classify_attacks
from benchmarks.obscuro_transfer.study import audit_frames


def material(frame):
    values=dict(p=1,n=3,b=3,r=5,q=9)
    return sum(values.get(s.lower(),0)*(1 if s.islower() else -1) for s in frame["board"])


def main(root,out):
    manifest=json.loads((root/"manifest.json").read_text())
    rows=[]
    for source in manifest["games"]:
        g=json.loads((ROOT/source["path"]).read_text())
        assert sha(ROOT/source["path"])==source["sha256"] and g["blackPlayerId"]==manifest["leader"]
        frames=g["frames"]
        audit_frames(g,10000)
        attacks,terminal=classify_attacks(g)
        side=g["result"]
        balance=material(frames[-2] if len(frames)>1 else frames[0])
        rows.append(dict(id=g["id"],outcome=side,reason=g["reason"],plies=len(frames)-1,
                         opponent=g["white"],opponentVersion=g["whiteVersion"],terminal=terminal,
                         attacks=attacks,materialAtPly={i:material(frames[i]) for i in (8,20,40,60) if i<len(frames)},
                         materialBeforeLast=balance,materialEightPliesBeforeEnd=material(frames[max(0,len(frames)-9)])))
    summary=dict(games=len(rows),outcomes=Counter(r["outcome"] for r in rows),reasons=Counter(r["reason"] for r in rows))
    for winner,loser,result in (("black","white","0-1"),("white","black","1-0")):
        cases=[r for r in rows if r["outcome"]==result and r["terminal"]]
        assert all(r["terminal"]["loser"]==loser for r in cases)
        side=1 if winner=="black" else -1
        summary[winner]=dict(kingWins=len(cases),before=Counter(r["terminal"]["before"] for r in cases),
                alternativeSurvived=sum(bool(r["terminal"]["truthSafeMoves"]) for r in cases),
                hiddenBefore=sum(all(not a["visible"] for a in r["terminal"]["attackers"]) for r in cases),
                aheadEightPliesEarlier=sum(side*r["materialEightPliesBeforeEnd"]>0 for r in cases),
                threePlusEightPliesEarlier=sum(side*r["materialEightPliesBeforeEnd"]>=3 for r in cases),
                medianMaterialEightPliesEarlier=median(side*r["materialEightPliesBeforeEnd"] for r in cases) if cases else None)
    save(out,dict(summary=summary,games=rows,manifest=sha(root/"manifest.json"),script=sha(Path(__file__))))
    print(json.dumps(summary))


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
