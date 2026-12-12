"""Independently reconstruct White's choices and check every terminal continuation."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean, median
import sys

from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v8_black_defense.review_board_rule_forks import read
from benchmarks.v8_exchange_plan.study import POINTS, summarize
from benchmarks.v8_exchange_plan.white_responses import chess, describe, frequencies, referee


def audit(study):
    p=read(study/"protocol.json")
    root=Path(__file__).resolve().parents[2]
    assert (root/"benchmarks/plans"/(p["id"]+".json")).read_bytes()==(study/"protocol.json").read_bytes()
    assert read(study/"build.json")["binary"]==sha256((study/"brain").read_bytes()).hexdigest()
    q=read(study/"qualification/0/receipt.json")
    assert q["contracts"] and q["parity"]["identicalContinuation"] and q["parity"]["parity"]
    done=[json.loads(l) for l in (study/"forks-closed.jsonl").read_text().splitlines()]
    assert all(x["ok"] for x in done)
    rows=sorted((x["row"] for x in done),key=lambda r:r["index"])
    assert [r["seed"] for r in rows]==[o["seed"] for o in p["origins"]]
    assert len({r["seed"] for r in rows})==len(rows)
    assert summarize(rows,p)==read(study/"result.json")
    cases=[]
    total=0
    for row in rows:
        d=study/"forks"/str(row["index"])
        assert read(d/"receipt.json")==row
        if not row["enrolled"]:
            g=read(d/"unforked.json.gz")
            assert row["outcome"]==g["outcome"]
            audit_frames(dict(frames=g["frames"],**g["outcome"]),800)
            total+=1
            continue
        table=read(d/"plan.json")
        prefix=read(d/"prefix.json.gz")["frames"]
        ply=row["ply"]
        assert len(prefix)==ply+1
        records=read(d/"branches.json")
        a,b=records["paid"],records["ordinary"]
        assert a["snapshot"]==b["snapshot"] and a["draws"]==b["draws"]
        bs={}
        for label in (["paid","ordinary","planned"] if row["changed"] else ["paid","ordinary"]):
            g=read(d/(label+".json.gz"))
            assert g["frames"][:ply+1]==prefix and g["outcome"]==row["outcomes"][label]
            audit_frames(dict(frames=g["frames"],**g["outcome"]),800)
            total+=1
            bs[label]=g
        if not row["changed"]:
            assert row["outcomes"]["paid"]==row["outcomes"]["planned"]
            bs["planned"]=bs["paid"]
        capture=chess.Move.from_uci(row["capture"])
        board=referee.FowBoard()
        for f in prefix[1:]:
            board.push(chess.Move.from_uci(f["move"]))
        blackSAN=board.san(capture)
        board.push(capture)
        data=dict(index=row["index"],ply=ply,capture=blackSAN,applied=row["changed"],
                  outcomes={k:v["result"] for k,v in row["outcomes"].items()},charge=row["charge"],
                  forecastMassCovered=table.get("completedMass"), modeledWhiteMass=table.get("modeledWhiteMass"))
        for label,r in records.items():
            g=bs[label]
            if len(g["frames"])>ply+1:
                assert g["frames"][ply+1]["move"]==row["capture"] and g["frames"][ply+1]["clocks"]==[round(t,6) for t in r["afterCaptureClocks"]]
            if r["white"] is None: continue
            wr=g["trace"][ply+1]; m=chess.Move.from_uci(wr["move"])
            detail=describe(board,capture,m,g["frames"][ply+1]["white"],wr)
            assert m.uci()==r["white"]["move"] and detail["recaptureOptions"]==sorted(r["white"]["availableRecaptures"])
            assert detail["recaptured"]==r["white"]["recaptured"] and detail["otherCapture"]==r["white"]["otherCapture"]
            assert detail["newKingAttack"]==r["white"]["newAttackOnBlackKing"] and detail["visibleToResponder"]==r["white"]["visibleToWhite"]
            detail.update(SAN=board.san(m), alternativesSAN=[board.san(chess.Move.from_uci(a)) for a in detail["recaptureOptions"]])
            if table.get("whiteMoves"):
                denom=sum(table["whiteMoves"].values())
                if denom>0:
                    detail["forecastRecapture"]=sum(table["whiteMoves"].get(a,0.) for a in table["whiteMoves"] if chess.Move.from_uci(a).to_square==capture.to_square)/denom
                    detail["forecastActual"]=table["whiteMoves"].get(m.uci(),0.)/denom
            data[label+"White"]=detail
        if row["changed"]:
            original,chosen=bs["paid"]["frames"],bs["planned"]["frames"]
            assert original[:ply+3]==chosen[:ply+3]
            assert original[ply+3]["clocks"]==chosen[ply+3]["clocks"]
            assert a["pair"]["paid"]["probes"]==a["pair"]["planned"]["probes"]
            v=board.copy();v.push(chess.Move.from_uci(a["white"]["move"]))
            data["plannedSAN"]=v.san(chess.Move.from_uci(chosen[ply+3]["move"]))
            data["ordinarySAN"]=v.san(chess.Move.from_uci(original[ply+3]["move"]))
        second=a["second"]
        if second:
            key="".join(f["black"] for f in bs["paid"]["frames"][ply+1:ply+3])
            assert key=="".join(second["views"]) and (key in table["entries"])==second["matched"]
            if row["changed"]:
                entry=table["entries"][key]
                assert entry["move"]==second["selected"] and entry["scores"][entry["move"]]-entry["scores"][second["native"]]>=.02
                assert second["native"]==bs["paid"]["frames"][ply+3]["move"]
                assert second["selected"]==bs["planned"]["frames"][ply+3]["move"]
        data.update(reason=(second or {}).get("reason","no second decision"),matched=row["matched"])
        cases.append(data)
    white=[c["paidWhite"] for c in cases if "paidWhite" in c]
    priced=[d for d in white if "forecastRecapture" in d]
    actual=[bool(d["recaptured"]) for d in priced]
    comp={k:0. for k in ("paid","ordinary","planned")}
    for c in cases:
        for k,v in c["outcomes"].items(): comp[k]+=POINTS[v]
    assert comp==read(study/"result.json")["points"]
    return dict(verifiedTerminals=total, verifiedOrigins=len(rows), points=comp, white=frequencies(white),
                whiteForecast=dict(cases=len(priced), observed=sum(actual),
                                   expected=sum(d["forecastRecapture"] for d in priced),
                                   playedMoveInForecast=sum(d["forecastActual"]>0 for d in priced),
                                   brier=mean((d["forecastRecapture"]-r)**2 for d,r in zip(priced,actual)) if priced else None,
                                   historicalConstantBrier=mean((111/191-r)**2 for r in actual) if priced else None),
                medianChargedSeconds=median(c["charge"] for c in cases) if cases else None,
                secondDecision=Counter(c["reason"] for c in cases),
                byWhiteReply={k:dict(n=len(xs), changed=sum(c["applied"] for c in xs),
                                     netVsPaid=sum(POINTS[c["outcomes"]["planned"]]-POINTS[c["outcomes"]["paid"]] for c in xs))
                              for k,xs in ((k,[c for c in cases if c.get("paidWhite",{}).get("recaptured")==v])
                                           for k,v in [("recapture",True),("other",False)])},cases=cases)


if __name__=="__main__":
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
