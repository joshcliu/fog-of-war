"""Audit each native focal king loss using its final private view and one-ply referee alternatives."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
from benchmarks.v7_hidden_mobility.endings import referee,chess

def run(base,output,opposing=False):
    records=[]
    for p in sorted((base/"match").glob("*/audited.json")):
        r=json.loads(p.read_bytes())
        if r["points"]!=int(opposing) or r["reason"]!="King capturable":continue
        if opposing and r["opponent"] not in ("v6","v7"):continue
        side=r["color"]
        if opposing:side="black" if side=="white" else "white"
        white=side=="white"
        with gzip.open(p.parent/"replay.json.gz","rt") as g:frames=json.load(g)["frames"]
        with gzip.open(p.parent/(side+".jsonl.gz"),"rt") as g:turns=[json.loads(line) for line in g]
        if (len(frames)-2)%2!=int(not white):continue
        before=referee.FowBoard()
        for f in frames[1:-1]:before.push(chess.Move.from_uci(f["move"]))
        final=turns[-1];action=frames[-1]["move"]
        if final["move"]!=action:continue
        before_view=frames[-2][side]
        safe=[];attacked=None;count=0
        for m in referee.fow_moves(before):
            count+=1
            child=before.copy(stack=False);child.push(m)
            king=child.king(white)
            attackers=list(child.attackers(not white,king)) if king is not None else []
            if not attackers and king is not None:safe.append(m.uci())
            if m.uci()==action:attacked=attackers
        assert attacked
        records.append(dict(game=r["id"],arm=r["arm"],opponent=r["opponent"],action=action,
                 alternativesKeepingKingSafe=len(safe),legal=count,visibleAttacker=any(before_view[s]!="?" for s in attacked),
                 source=final.get("decisionSource"),approximate=final.get("approximateBelief"),positions=final.get("positions"),
                 everOverflow=r["seats"][side]["overflow"],everEmpty=r["seats"][side]["empty"],
                 switch=bool(final.get("mobilitySwitch")),clock=final["bank"]))
    groups=defaultdict(Counter)
    for r in records:
        for key in ((r["arm"],"field"),(r["arm"],r["opponent"])):
            c=groups[key];c["kingLosses"]+=1
            c["lastMoveSearched"]+=r["source"]=="search"
            c["searchedWithoutRecordedOverflow"]+=r["source"]=="search" and not r["everOverflow"]
            c["genuineExactLastSearch"]+=r["source"]=="search" and r["approximate"] is False and bool(r["positions"])
            c["hiddenAttacker"]+=not r["visibleAttacker"]
            c["trueBoardOnePlyEscape"]+=bool(r["alternativesKeepingKingSafe"])
            c["differentLastMoveFromNative"]+=r["switch"]
    output.write_text(json.dumps(dict(summary={"/".join(k):dict(v) for k,v in groups.items()},cases=records),indent=2)+"\n")
if __name__=="__main__":run(Path(sys.argv[1]),Path(sys.argv[2]),"--opposing-native" in sys.argv[3:])
