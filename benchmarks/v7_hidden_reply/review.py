"""Audit realized threats, native counterfactuals, material and time on sealed games."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean,median
import subprocess
import sys
import tempfile
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_hidden_reply.build import ROOT,HERE

VALUES=dict(p=1,n=3,b=3,r=5,q=9,k=0)
def material(s,white):
    return sum(VALUES[c.lower()]*(1 if c.isupper()==white else -1) for c in s if c.isalpha())

def run(study,stage,out):
    cases=[];inputs=[]
    for f in sorted((study/stage).glob("*/audited.json")):
        row=json.loads(f.read_bytes())
        prefix=len(row["opening"])
        with gzip.open(f.parent/"replay.json.gz","rt") as g:frames=json.load(g)["frames"]
        opposite="black" if row["color"]=="white" else "white"
        with gzip.open(f.parent/(row["color"]+".jsonl.gz"),"rt") as g:logs=[json.loads(l) for l in g]
        others=[]
        if (f.parent/(opposite+".jsonl.gz")).exists():
            with gzip.open(f.parent/(opposite+".jsonl.gz"),"rt") as g:others=[json.loads(l) for l in g]
        tokens=[frame["move"] for frame in frames[1:]]
        for d in row["decisions"]:
            assert d["ply"]>prefix and tokens[d["ply"]-1]==d["move"]
            tokens[d["ply"]-1]+="/"+d["parent"]
        mode="specialist" if (study/"sources/response_weights.hpp").is_file() and row["variant"]=="combined" else "generic"
        inputs.append(mode+" "+" ".join(tokens)+"\n")
        cases.append((row,frames,logs,others))
    with tempfile.TemporaryDirectory() as d:
        t=Path(d);src=study/"sources";exe=t/"probe"
        define="#define AUDIT_OBSCURO_RESPONSE 1\n" if (src/"response_weights.hpp").is_file() else ""
        main=define+(src/"brain.cpp").read_text().split("int main(",1)[0]+(HERE/"review-probe.inc").read_text()
        (t/"probe.cpp").write_text(main)
        subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",src,"-I",ROOT/"benchmarks/v7_offer_cost",t/"probe.cpp","-o",exe],check=True)
        results=subprocess.run([exe],input="".join(inputs),text=True,capture_output=True,check=True).stdout.split("end\n")
    assert results.pop()=="" and len(results)==len(cases)
    switches=[];games=[]
    for (row,frames,logs,others),output in zip(cases,results):
        white=row["color"]=="white";seat=int(not white)
        points=row["points"];variant=row["variant"];rival=row["opponent"]
        mat=[material(f["board"],white) for f in frames]
        clock=[t["replySeconds"] for t in logs if t.get("replySeconds") is not None]
        games.append(dict(game=row["id"],variant=variant,rival=rival,points=points,plies=len(mat)-1,
             lowClock=min(f["clocks"][seat] for f in frames),seconds=mean(clock) if clock else None,
             fellBehind=any(max(mat[i:i+5])<=-3 for i in range(len(mat)-4)),endMaterial=mat[-1]))
        records=[line.split() for line in output.splitlines()]
        assert len(records)==len(row["decisions"])
        for raw,d in zip(records,row["decisions"]):
            ply=int(raw[0]);assert ply==d["ply"]
            # The next move after our ply p is the opponent's zero-indexed floor(p/2) turn.
            opp_index=(ply-1)//2 if white else ply//2
            who=others[opp_index] if d["reply"] and opp_index<len(others) else {}
            t=logs[(ply-1)//2]
            switches.append(dict(game=row["id"],variant=variant,rival=rival,points=points,side=row["color"],
                **d,exampleReplyOnTrueBoard=None if raw[7]=="-" else raw[7],
                offeredMaterial=int(raw[8]),parentOfferedMaterial=int(raw[9]),real=float(raw[1]),nativeReal=float(raw[2]),
                replyFatal=int(raw[3]),sameReplyAfterParent=int(raw[4]),hiddenReplies=int(raw[5]),safe=int(raw[6]),
                exact=t.get("approximateBelief") is False,source=who.get("decisionSource",who.get("source")),
                oppExact=who.get("approximateBelief") is False,oppPositions=who.get("positions"),
                liveMaterial=mat[ply-1],materialAfterReply=mat[min(ply+1,len(mat)-1)],nativeCost=t["hiddenReplyNativeCost"],
                rootModel=t["hiddenReplyChosenMass"],rootModelParent=t["hiddenReplyBaseMass"]))
    def summary(sub):
        if not sub:return {}
        return dict(switches=len(sub),realOpportunity=sum(r["real"]>0 for r in sub),
            actualMoreThanParent=sum(r["real"]>r["nativeReal"]+1e-6 for r in sub),
            realizedWin=sum(r["terminalOnReply"] for r in sub),
            actualResponseMatchesLoggedExample=sum(r["reply"]==r["predicted"] for r in sub),
            bothWouldLose=sum(r["terminalOnReply"] and r["sameReplyAfterParent"]==1 for r in sub),
            counterReplyLegalAndSafe=sum(r["terminalOnReply"] and r["sameReplyAfterParent"]==0 for r in sub),
            onlyAttackOffersPiece=sum(r["offeredMaterial"]>=3>r["parentOfferedMaterial"] for r in sub),
            onlyParentOffersPiece=sum(r["parentOfferedMaterial"]>=3>r["offeredMaterial"] for r in sub),
            bothOfferPiece=sum(min(r["offeredMaterial"],r["parentOfferedMaterial"])>=3 for r in sub),
            lostMaterialOnReply=sum(r["materialAfterReply"]<=r["liveMaterial"]-3 for r in sub),
            medianModelProbability=median(r["rootModel"] for r in sub),medianTrueBoardModel=median(r["real"] for r in sub))
    groups={f"{v}/{s}":summary([r for r in switches if r["variant"]==v and (s=="all" or r["rival"]==s)])
            for v in {r["variant"] for r in switches} for s in ("all","v7","v6","misty","greedy")}
    flavors={}
    for variant in sorted({g["variant"] for g in games}):
        g=[r for r in games if r["variant"]==variant]
        flavors[variant]=dict(games=len(g),sustainedThreePointDeficit=sum(r["fellBehind"] for r in g),
                 medianPlies=median(r["plies"] for r in g),medianLowestClock=median(r["lowClock"] for r in g),
                 averageMoveSeconds=mean(r["seconds"] for r in g if r["seconds"] is not None))
    out.write_text(json.dumps(dict(summary=groups,games=flavors,changes=switches),indent=2)+"\n")
if __name__=="__main__":
    with compute_slot("hidden-reply-field-review"):run(Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]))
