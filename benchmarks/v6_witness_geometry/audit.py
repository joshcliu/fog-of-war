"""Reconcile the registered coverage, private endpoints and move changes from raw worker replies."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys

def audit(out):
    read=lambda p:json.loads(p.read_bytes())
    plan=read(out/"protocol.json");gate=read(out/"gate.json")
    manifest=read(out/"build.json")
    assert hashlib.sha256((out/"brain").read_bytes()).hexdigest()==manifest["sha256"]
    assert all(hashlib.sha256((out/"sources"/f).read_bytes()).hexdigest()==v for f,v in manifest["sources"].items())
    assert not any(read(out/"completion.json")["codes"])
    panels={}
    for k,p in gate["panels"].items():
        cases=[]
        for c,g in zip(plan["cases"],p["rows"],strict=True):
            folder=out/f"case-{g['i']}";arms=[read(folder/f"r{k}-a{a}.json") for a in (0,1)]
            a,b=[arm["rows"][-1] for arm in arms]
            assert a["seq"]==b["seq"]==c["turn"] and a["bank"]==b["bank"]
            assert all(r["legal"] and not r["geometryError"] for arm in arms for r in arm["rows"])
            assert a["activeDigest"]==b["activeDigest"] and a["reserveDigest"]==b["reserveDigest"]
            assert not any(r["geometryUsed"] or r["carryLaunched"] for r in arms[0]["rows"]+arms[1]["rows"][:-1])
            assert g["children"]==b["geometryChildren"] and g["used"]==b["geometryUsed"]
            assert g["late"]==c["priorIneligible"] and abs(1-b["measuredSeconds"]/a["measuredSeconds"]-g["timeSavedFraction"])<1e-10
            cases.append(dict(index=g["i"],group=c["group"],late=g["late"],used=g["used"],children=g["children"],
                            moveAgree=a["choice"]==b["choice"],uciAgree=a["uciReceipt"]==b["uciReceipt"],
                            capped=b["geometryCapped"],samePolicy=a["strategy"]==b["strategy"]))
        stats={}
        for group in ("slow","ordinary"):
            rows=[r for r in cases if r["group"]==group]
            stats[group]=dict(n=len(rows),active=sum(bool(r["used"]) for r in rows),totalPreparedChildrenUsed=sum(r["children"] for r in rows),
                medianChildren=median(r["children"] for r in rows),sameMove=sum(r["moveAgree"] for r in rows),
                sameUci=sum(r["uciAgree"] for r in rows),samePolicy=sum(r["samePolicy"] for r in rows),memoryCap=sum(r["capped"] for r in rows))
        panels[k]=dict(stats=stats,cases=cases)
    return panels

if __name__=="__main__":print(json.dumps(audit(Path(sys.argv[1])),indent=2))

