"""Check the two arms reached identical complete private endpoints on every enrolled turn."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.v6_provisional_search.study import read,digest


def audit(out):
    plan=read(out/"protocol.json")
    summary=read(out/"summary.json")
    assert summary["binary"]==digest(out/"preview")
    for name,pin in summary["sources"].items():
        assert digest(out/"source"/name)==pin
    source_hash=hashlib.sha256()
    rows=[]
    for i,case in enumerate(plan["cases"]):
        pair=[]
        for arm in range(2):
            path=out/f"{i}-{arm}"/"result.json"
            source_hash.update(path.read_bytes())
            report=read(path)
            assert report["case"]==case
            assert report["lane"][0]!=report["lane"][2]
            pair.append(report)
        left,right=pair
        assert left["transcript"]==right["transcript"] and left["seed"]==right["seed"] and left["lane"]==right["lane"]
        assert [r["turn"] for r in right["turns"]]==list(range(case["first"],case["last"]+1))
        assert len(left["turns"])==len(right["turns"])
        earlier=0
        anchors=[]
        for l,r in zip(left["turns"],right["turns"]):
            assert all(l[k]==r[k] for k in ("turn","fullCount","referenceExposed","overflows","standby","bank"))
            assert not l["bookmarkCursor"] and r["bookmarkBoards"]>=r["bookmarkCursor"]>=earlier
            earlier=r["bookmarkCursor"]
            if r.get("backfilled"):
                assert r["bookmarkCursor"]>0 and r["retained"]>0 and r["fullCount"]>0
            anchors.append(r["anchorSeconds"])
        rows.append(dict(case=i,group=case["group"],turns=len(right["turns"]),readyOff=sum(r["usable"] for r in left["turns"]),
             readyOn=sum(r["usable"] for r in right["turns"]),refills=[r["turn"] for r in right["turns"] if r.get("backfilled")],
             anchorSeconds=anchors[0],anchorSize=right["turns"][0]["bookmarkBoards"],
             fullMembershipVerifiedOn=sum(bool(r.get("checkedFullMembership")) for r in right["turns"]),
             differentMovesWhenBothReady=sum(l["usable"] and r["usable"] and l["move"]!=r["move"] for l,r in zip(left["turns"],right["turns"])),
             safetyGained=sum(l["chosenLosesKing"] and not r["chosenLosesKing"] for l,r in zip(left["turns"],right["turns"])),
             safetyLost=sum(r["chosenLosesKing"] and not l["chosenLosesKing"] for l,r in zip(left["turns"],right["turns"]))))
    for group in ("development","validation","fast"):
        sub=[r for r in rows if r["group"]==group]
        assert sum(r["readyOn"] for r in sub)==summary[group]["1"]["usable"]
        assert sum(r["readyOff"] for r in sub)==summary[group]["0"]["usable"]
    result=dict(rows=rows,allCaseData=source_hash.hexdigest(),decision=summary["eligibleForLiveForks"])
    path=out/"replay-audit.json"
    if path.exists():assert read(path)==result
    else:path.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))


if __name__=="__main__":
    with compute_slot("Independent private checkpoint replay review"):
        audit(Path(sys.argv[1]))

