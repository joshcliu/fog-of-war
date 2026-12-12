"""Re-evaluate the deep panel's observation-contingent policy on a wider private sample."""
from collections import Counter,defaultdict
from ctypes import POINTER,byref,c_char_p,c_double,c_int
from pathlib import Path
from statistics import mean,median
from time import monotonic
import json
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.strategic_options.first_reply import Group
from benchmarks.strategic_options.first_reply_study import FirstReply,HERE,LIB,WEIGHTS,compute_slot,read,save,sha,torch
from benchmarks.strategic_options.history_plans import root_weights,tracker
from benchmarks.strategic_options.policy import safe_menu,strings

DESIGN=HERE/"wide_policy_reuse.json"
PARENT=ROOT/"results/local-paired-width-search-2026-11-17-v1"


class Reuse(FirstReply):
    def __init__(self,lib,weights):
        super().__init__(lib,weights)
        self.lib.fr_policy_values.argtypes=[POINTER(c_char_p),POINTER(c_int),c_int,POINTER(c_double),POINTER(c_double),c_double,POINTER(c_double)]

    def strategy(self,g,view,end):
        fens=list(g.paths)
        value,move=c_double(),c_int()
        s=self.lib.fr_deepen(strings(fens),(c_double*len(fens))(*(g.paths[f] for f in fens)),len(fens),view,
                             self.engine.odds,self.engine.head,end-monotonic(),byref(value),byref(move))
        if s==0:raise TimeoutError
        if s!=1:raise ValueError("Empty common continuation")
        return move.value,value.value

    def fixed(self,entries,deadline):
        # The same board can occur with different private histories and different policies.
        pairs=list(entries)
        if not pairs:return 0.
        n=len(pairs);values=(c_double*n)()
        status=self.lib.fr_policy_values(strings([f for f,_ in pairs]),
               (c_int*n)(*(m for _,m in pairs)),n,self.engine.odds,self.engine.head,deadline-monotonic(),values)
        if status==0:raise TimeoutError
        if status!=1:raise ValueError("A learned private policy gave an illegal move")
        return sum(v*entries[k] for k,v in zip(pairs,values,strict=True))

    def choose(self,row,views,actions,roots,deadline,validate=False):
        start=monotonic();stages=[]
        assert len(roots)==128 and len(set(roots))==128 and actions[0]==row["move"] and actions[1] in safe_menu(row)
        hero=row["ply"]%2==0
        inst=tracker(hero)
        for v in views:inst.observe(v)
        cache={};pairs=[]
        def check():
            if monotonic()>=deadline:raise TimeoutError
        def add(new):
            for fen in new:
                check()
                both=[self.expand(fen,views[-1],a) for a in actions]
                assert (both[0] is None)==(both[1] is None)
                pairs.append(both)
        def groups(n):
            weights=root_weights(inst,roots[:n])
            norm=sum(w for p,w in zip(pairs,weights,strict=True) if p[0] is not None)
            if not norm:raise ValueError("All roots terminal")
            tables=[defaultdict(Group),defaultdict(Group)];shallow=[0.,0.];prefix=[{},{}]
            for j,(pair,w) in enumerate(zip(pairs,weights,strict=True)):
                if j==32:prefix=[{k:g.mass for k,g in tab.items()} for tab in tables]
                check()
                if pair[0] is None:continue
                for i,data in enumerate(pair):
                    shallow[i]+=w/norm*self.board_value(data,w/norm,tables[i],not hero,cache,Counter()).value
            return shallow,tables,prefix
        defaults=[];policies=[{},{}]
        def projected(base,tables):
            output=base.copy();coverage=[]
            for k,t in enumerate(tables):
                chosen=Counter();missing=0.;matched=0.;before=0.
                for key,g in t.items():
                    if key in policies[k]:
                        move=policies[k][key]
                        for fen,w in g.paths.items():chosen[fen,move]+=w
                        matched+=g.mass;before+=g.shallow
                    else:missing+=g.mass
                output[k]+=self.fixed(chosen,deadline)-before+missing*defaults[k]
                coverage.append(dict(known=matched,novel=missing))
            return output,coverage
        try:
            add(roots[:32]);base,tables,_=groups(32);values=base.copy()
            for k,t in enumerate(tables):
                mass=0.
                for key,g in t.items():
                    check();act,v=self.strategy(g,key[1],deadline)
                    policies[k][key]=act
                    values[k]+=v-g.shallow;mass+=g.mass
                defaults.append((values[k]-base[k])/mass if mass else 0.)
            check()
            stages.append(dict(n=32,values=values,choice=int(values[1]-values[0]>=.03),seconds=monotonic()-start))
            if validate:
                check_values,_=projected(base,tables)
                assert max(abs(a-b) for a,b in zip(values,check_values,strict=True))<1e-8
            add(roots[32:]);wide,tables,prefix=groups(128)
            values,coverage=projected(wide,tables)
            for k,cov in enumerate(coverage):
                cov["knownFromNewWorlds"]=cov["known"]-sum(prefix[k].values())
            check()
            stages.append(dict(n=128,values=values,choice=int(values[1]-values[0]>=.03),seconds=monotonic()-start,coverage=coverage))
        except TimeoutError:pass
        return dict(choice=stages[-1]["choice"] if stages else 0,stages=stages,seconds=monotonic()-start)


def study():
    torch.set_num_threads(1)
    out=ROOT/"results"/read(DESIGN)["id"];out.mkdir(exist_ok=False)
    src=out/"wide-policy.cpp";lib=src.with_suffix(".so")
    src.write_text(LIB.with_suffix(".cpp").read_text()+'\n#include "wide_policy_reuse.hpp"\n')
    subprocess.run(["c++","-O3","-std=c++17","-shared","-fPIC","-I",HERE,src,"-o",lib],check=True)
    model=Reuse(lib,WEIGHTS)
    origins=read(PARENT/"origins.json");prior=read(PARENT/"review.json")
    results=[];better=worse=0;errors=[];coverage=[]
    for i,(c,r) in enumerate(zip(origins,prior["rows"],strict=True)):
        folder=ROOT/c["folder"]
        with (folder/"candidate.jsonl").open() as f:row=next(r for r in map(json.loads,f) if r["ply"]==c["ply"])
        assert row["digest"]==c["digest"]
        o=[row["roots"][j] for j in c["order"]]
        views=[fr[c["side"]] for fr in read(folder/"replay.json")["frames"][:c["ply"]+1]]
        reports={}
        for arm in (("timed","fixed") if i%2==0 else ("fixed","timed")):
            reports[arm]=model.choose(row,views,c["actions"],o,monotonic()+(.75 if arm=="timed" else 90),validate=arm=="fixed")
        long=reports["fixed"]["stages"][-1];assert long["n"]==128
        prev=r["hybrid"]["choice"];truth=r["exact"]["choice"];new=reports["timed"]["choice"]
        better+=new==truth and prev!=truth;worse+=new!=truth and prev==truth
        ref=r["exact"]["stages"][-1]["values"]
        vals=long["values"]
        errors.append(abs((vals[1]-vals[0])-(ref[1]-ref[0])))
        coverage.extend(g["knownFromNewWorlds"]/(g["knownFromNewWorlds"]+g["novel"]) for g in long["coverage"] if g["knownFromNewWorlds"]+g["novel"]>1e-9)
        results.append(dict(origin=i,**reports))
    duration=median(r["timed"]["seconds"] for r in results)
    stats=dict(origins=len(results),newCorrect=better,newIncorrect=worse,meanGapError=mean(errors),
               scalarError=prior["summary"]["hybrid"]["meanAbsoluteGapError"],medianSeconds=duration,
               completed128=sum(bool(r["timed"]["stages"]) and r["timed"]["stages"][-1]["n"]==128 for r in results),
               meanKnownFractionOfNewNonterminalMass=mean(coverage))
    stats["warrantsFreshQualification"]=better>=1 and worse==0 and stats["meanGapError"]<stats["scalarError"] and duration<.75
    save(out/"protocol.json",read(DESIGN))
    save(out/"review.json",dict(summary=stats,rows=results,inputs={str(f.relative_to(ROOT)):sha(f) for f in
        (DESIGN,Path(__file__).resolve(),lib,src,HERE/"wide_policy_reuse.hpp",PARENT/"origins.json",PARENT/"review.json",WEIGHTS)}))
    print(stats)


if __name__=="__main__":
    with compute_slot("check deep private continuation policies on held-out worlds"):
        study()

