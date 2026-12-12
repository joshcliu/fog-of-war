"""Audit the actual strong-team actions on the positions selected for expensive updates."""
from statistics import mean

from benchmarks.v7_information_cost import clock_cost as study

base=study.base
PLAN=base.read(study.HERE/"expensive-team-choices-protocol.json")
OUT=base.ROOT/"results"/PLAN["id"]


def main():
    with base.compute_slot(PLAN["id"]):
        OUT.mkdir()
        base.save(OUT/"protocol.json",PLAN)
        result=base.read(study.OUT/"result.json")
        assert base.hash_file(study.OUT/"sealed.json")==result["sealedSha256"]
        ledger=[]
        for r in base.read(study.OUT/"sealed.json")["cases"]:
            if r["linux"]:continue
            f=study.frames_of(r)
            h=r["ply"];side=int(r["side"]=="black")
            historic=f[h+1]["move"]
            a=study.audit(dict(r,choice=historic))
            b=study.audit(dict(r,native=historic,choice=r["native"]))
            assert a["changed"]==b["changed"]
            counts=a.get("work",[0,0])
            if a["changed"]:assert counts==b["work"][::-1]
            ledger.append(dict(game=r["id"],side=r["side"],panel=r["panel"],ply=h,
                positions=r["positions"],archive=r["hash"],native=r["native"],actual=historic,work=counts if a["changed"] else None,
                changed=a["changed"],relativeSaving=a["saving"] if a["changed"] and all(counts) else None if a["changed"] else 0.,
                newKingExposure=a.get("newRisk",0.),removedKingExposure=b.get("newRisk",0.),
                changeInVisibleDestination=a.get("visibilityChange",0.),
                actualMoveSeconds=f[h]["clocks"][side]+2-f[h+1]["clocks"][side]))
        assert len(ledger)==12
        panels={}
        for panel in ("Greek Gift","arena opponents"):
            rows=[r for r in ledger if r["panel"]==panel]
            assert len(rows)==6
            savings=[r["relativeSaving"] for r in rows if r["relativeSaving"] is not None]
            panels[panel]=dict(cases=len(rows),disagreements=sum(r["changed"] for r in rows),
                nonterminal=len(savings),cheaper=sum(x>0 for x in savings),costlier=sum(x<0 for x in savings),
                meanFractionSaved=mean(savings) if savings else None,
                meanChangeInVisibleDestination=mean(r["changeInVisibleDestination"] for r in rows),
                meanNetKingExposure=mean(r["newKingExposure"]-r["removedKingExposure"] for r in rows))
        base.save(OUT/"result.json",dict(panels=panels,cases=ledger,source=result["sealedSha256"],
                  auditLibrary=base.hash_file(study.OUT/"audit.so"),runner=base.hash_file(study.HERE/"expensive_team_choices.py")))
        print(panels,flush=True)


if __name__=="__main__":main()
