"""Reconcile paired time savings with work moved into the belief update."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys


def audit(out):
    read=lambda path: json.loads(path.read_bytes())
    protocol=read(out/"protocol.json")
    gates=read(out/"gate.json")
    builds=read(out/"build.json")
    assert hashlib.sha256((out/"brain").read_bytes()).hexdigest()==builds["sha256"]
    assert all(hashlib.sha256((out/"sources"/name).read_bytes()).hexdigest()==pin
               for name,pin in builds["sources"].items())
    assert all(code==0 for code in read(out/"completion.json")["statuses"])
    report={}
    for rounds in (24,0):
        panel=[]
        for i,case in enumerate(protocol["cases"]):
            rows=[read(out/f"case-{i}"/f"r{rounds}-arm{mode}.json")["rows"] for mode in (0,1)]
            assert all(len(es)==case["turn"] and all(e["legal"] for e in es) for es in rows)
            a,b=[es[-1] for es in rows]
            assert a["seq"]==b["seq"]==case["turn"] and a["bank"]==b["bank"]
            assert 0<=b["scoreUsed"]<=b["scoreReady"]<=512
            assert not any(e["earlyUci"] or e["scoreUsed"] for e in rows[0])
            assert not any(e["earlyUci"] or e["scoreUsed"] for e in rows[1][:-1])
            gated=gates["panels"][str(rounds)]["rows"][i]
            assert gated["case"]==i and gated["earlyCalls"]==b["earlyUci"]
            panel.append(dict(case=i,side=case["side"],turn=case["turn"],
                bank=a["bank"],serial=a["measuredSeconds"],enabled=b["measuredSeconds"],
                secondsSaved=a["measuredSeconds"]-b["measuredSeconds"],
                constructionSaved=a["constructionSeconds"]-b["constructionSeconds"],
                filterExtra=b["beliefSeconds"]-a["beliefSeconds"],
                overlap=b["overlappedSeconds"],eligible=b["scoreEligible"],
                scored=b["scoreUsed"],uci=b["earlyUci"],journalSeconds=b["journalSeconds"],
                fixedRootPolicySame=a["strategy"]==b["strategy"],sameMove=a["choice"]==b["choice"],
                uciReceiptSame=a["uciReceipt"]==b["uciReceipt"],
                reserveSame=a["reserveDigest"]==b["reserveDigest"],
                beliefSame=a["activeDigest"]==b["activeDigest"],
                rollbacks=b["prefixRollbacks"],restores=b["restores"]))
        active=[r for r in panel if r["uci"]>0 and r["scored"]>0]
        report[str(rounds)]=dict(eligible=sum(r["eligible"] for r in panel),active=len(active),
            totalEarlyCalls=sum(r["uci"] for r in panel),totalPublished=sum(r["scored"] for r in panel),
            identicalMoves=sum(r["sameMove"] for r in panel),identicalPolicies=sum(r["fixedRootPolicySame"] for r in panel),
            identicalUCI=sum(r["uciReceiptSame"] for r in panel),medianAbsoluteSecondsSaved=median(r["secondsSaved"] for r in panel),
            activeMedianConstructionSaved=median(r["constructionSaved"] for r in active) if active else None,
            activeMedianFilterExtra=median(r["filterExtra"] for r in active) if active else None,
            activeMedianOverlap=median(r["overlap"] for r in active) if active else None,
            cases=panel)
    return report


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))

