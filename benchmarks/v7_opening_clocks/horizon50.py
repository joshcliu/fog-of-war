"""All-game and phase-specific measurements for a 50-move bank target at 180+2."""
from collections import Counter
import gzip
import json
from pathlib import Path
import shutil
from statistics import mean, median
import subprocess
from unittest.mock import patch

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import opening_credit_field as field

ARMS = ("ordinary","spend","trim","both")


def build(p,out):
    src=out/"phase-sources"
    shutil.copytree(field.ROOT/p["parent"]/"sources",src)
    shutil.copyfile(Path(__file__).with_name("horizon50.hpp"),src/"opening_credit.hpp")
    header=src/"search.hpp"
    header.write_text(replace(header.read_text(),'m.set("creditUsed",credits->used);',
        'm.set("phaseDelta",credits->delta);m.set("phaseTarget",credits->target);m.set("creditUsed",credits->used);'))
    subprocess.run(["c++","-std=c++17","-O3","-pthread",src/"brain.cpp","-o",out/"phase"],check=True)
    return {"binary":field.digest(out/"phase"),"header":field.digest(src/"opening_credit.hpp"),"search":field.digest(header)}


def contract(out):
    source=out/"horizon-contract.cpp"
    source.write_text('''#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdlib>
#include <string>
#include "phase-sources/opening_credit.hpp"
int main(){
    for(const std::string mode:{"ordinary","spend","trim","both"}){
        setenv("FOGITOS_PHASE_CLOCK",mode.c_str(),1);
        OpeningCredits clock;
        clock.bank=180.; clock.turn=1;
        const bool front=mode=="spend" || mode=="both", tail=mode=="trim" || mode=="both";
        double extra=1.1*clock.allocate(.05,1.,170.);
        assert(front ? extra>4. && extra<=5. : extra==0.);
        clock.turn=50; clock.bank=32.; clock.belief=5.;
        assert(clock.allocate(.05,1.,170.)==0.);
        clock.bank=180.; clock.belief=0.;
        assert(clock.allocate(.05,1.,.5)==0.);
        clock.turn=51;
        assert(std::abs(clock.allocate(.05,1.,120.) - (tail ? -.5 : 0.))<1e-12);
        assert(clock.allocate(.05,.3,120.)==0.);
    }
}''')
    exe=out/"horizon-contract"
    subprocess.run(["c++","-std=c++17",source,"-o",exe],check=True)
    subprocess.run([exe],check=True)


def specs(p,stage):
    pairs=24 if stage=="match" else 1
    first=p["phaseSeed"] if stage=="match" else p["phaseSafetySeed"]
    return [dict(id=f"v7-{first+i}-{color}-{arm}",arm=arm,stage=stage,seed=first+i,color=color,
                 opponent="v7",workers=0,whiteSeed=first+i+1000000*(i%2),blackSeed=first+i+1000000*(1-i%2))
            for i in range(pairs) for color in field.COLORS for arm in ARMS]


def audit(rows,arm):
    desired,trimmed=[],[]
    search=belief=0.
    for t,r in enumerate(rows,1):
        assert r["decision"]==t
        if r["decisionSource"]!="search":
            continue
        search+=r["searchSeconds"]
        belief+=r["beliefSeconds"]
        loop=r["creditBaseLoop"]
        target=delta=0.
        if t<=50 and arm in ("spend","both"):
            target=30+150*((50-t)/50)**1.5
            reserve=.25+1.1*loop
            cost=r["beliefSeconds"]+r["constructionSeconds"]+reserve
            delta=max(0,min(5,r["bank"]+2-target-cost,r["bank"]-30-cost,r["creditHeadroom"]-reserve))
        elif t>50 and arm in ("trim","both"):
            delta=1.1*(min(loop,.5)-loop)
        assert abs(r["phaseDelta"]-delta)<.0001 and abs(r["phaseTarget"]-target)<.0001
        assert r["creditGranted"]==(delta>0)
        if delta>0:
            desired.append(delta)
        if delta<0:
            trimmed.append(delta)
    return dict(positiveSeconds=sum(desired),trimmedSeconds=-sum(trimmed),grants=len(desired),trims=len(trimmed),
                measuredSearchSeconds=search, measuredBeliefSeconds=belief)


def play(p,dest):
    original=field.launch
    def launch(plan,spec,focal,seed,log):
        if not focal:
            return original(plan,spec,focal,seed,log)
        args=field.candidate_args(plan,log,seed,"scheduled")
        args[args.index("--brain")+1]=str(field.ROOT/plan["output"]/"phase")
        args.insert(1,"FOGITOS_PHASE_CLOCK="+spec["arm"])
        return args
    with patch.object(field,"launch",launch),patch.object(field,"read_allocations",audit):
        field.play(p,dest)
    row=field.read(dest/"audited.json")
    side=row["color"]
    with gzip.open(dest/"replay.json.gz","rt") as f:
        frames=json.load(f)["frames"]
    index=int(side=="black")
    moves=frames[1+index::2]
    log=dest/(side+".jsonl.gz")
    trace=field.bank.traces(log)[:len(moves)] if log.exists() else []
    row["bankAfter50"]=moves[49]["clocks"][index] if len(moves)>=50 else None
    row["phaseTimes"]={}
    for label,lo,hi in (("1-25",0,25),("26-50",25,50),("51+",50,len(moves))):
        played=moves[lo:hi]
        sample=trace[lo:hi]
        searches=[r for r in sample if r["decisionSource"]=="search"]
        charges=[frames[f["ply"]-1]["clocks"][index]+2-f["clocks"][index] for f in played]
        row["phaseTimes"][label]=dict(turns=len(played), completed=len(searches),samples=len(sample),
                  belief=sum(r["beliefSeconds"] for r in searches),search=sum(r["searchSeconds"] for r in searches),
                  charged=sum(charges),sources=dict(Counter(r["decisionSource"] for r in sample)))
    field.save(dest/"audited.json",row)


def summarize(rows,stage,interval):
    cells={a:{(r["seed"],r["color"]):r for r in rows if r["arm"]==a} for a in ARMS}
    keys=set(cells["ordinary"]); assert all(set(v)==keys for v in cells.values())
    seeds=sorted({s for s,_ in keys})
    assert len(keys)==len(seeds)*2 and len(rows)==len(keys)*4
    summary={}
    for a,cell in cells.items():
        vals=list(cell.values())
        banks=[r["bankAfter50"] for r in vals if r["bankAfter50"] is not None]
        summary[a]=dict(points=sum(r["points"] for r in vals),games=len(vals),forfeits=[r["id"] for r in vals if r["forfeit"]],
                        reached50=len(banks),medianBankAfter50=median(banks) if banks else None,
                        gamesWithAdds=sum(r["grants"]>0 for r in vals),gamesWithTrims=sum(r["trims"]>0 for r in vals),
                        medianSecondsAdded=median(r["positiveSeconds"] for r in vals),phase={})
        for label in ("1-25","26-50","51+"):
            samples=[r["phaseTimes"][label] for r in vals]
            den=sum(r["completed"] for r in samples);n=sum(r["turns"] for r in samples)
            summary[a]["phase"][label]=dict(turns=n,completed=den,
                  chargedPerTurn=sum(r["charged"] for r in samples)/n if n else None,
                  beliefPerCompletedTurn=sum(r["belief"] for r in samples)/den if den else None,
                  searchPerCompletedTurn=sum(r["search"] for r in samples)/den if den else None)
    contrasts={}
    for high,low in (("spend","ordinary"),("trim","ordinary"),("both","spend"),("both","trim"),("both","ordinary")):
        differences=[mean(cells[high][s,c]["points"]-cells[low][s,c]["points"] for c in field.COLORS) for s in seeds]
        contrasts[high+"-"+low]=dict(gain=mean(differences),paired95=interval(differences))
    result=dict(stage=stage,arms=summary,contrasts=contrasts)
    if stage=="match":
        enough_late=all(summary[a]["gamesWithTrims"]>=12 for a in ("trim","both"))
        result["lateExposureQualified"]=enough_late
        result["qualifiedForIndependentTest"]=[a for a in ("spend","trim","both")
            if summary[a]["points"]>=30 and not summary[a]["forfeits"] and not summary["ordinary"]["forfeits"]
            and contrasts[a+"-ordinary"]["paired95"][0]>0 and (a=="spend" or enough_late)]
    return result
