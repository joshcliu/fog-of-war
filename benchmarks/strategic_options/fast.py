"""Build and qualify the algebraic shortcut against complete old conditional policies."""
from pathlib import Path
from statistics import median
import subprocess
from time import monotonic

from benchmarks.strategic_options.policy import Options
from benchmarks.submission_composition.study import ROOT,read,save,sha

HERE=Path(__file__).resolve().parent


def compile_fast(original,folder):
    source=(HERE/'options.cpp').read_text()
    before,marker,tail=source.partition('double leaf(')
    body,after,rest=tail.partition('struct Group {')
    assert marker and after and 'responses(b,choices,logits,head)' in body
    file=folder/'options-fast.cpp'
    file.write_text(before+(HERE/'fast_leaf.hpp').read_text()+'\n'+after+rest)
    subprocess.run([*original,'-I',HERE,file,'-o',folder/'fast-options.so'],check=True)
    return folder/'fast-options.so'


def qualify(plan,folder,reference,fast):
    models=[ROOT/plan[k] for k in ('odds','head')]
    engines=[Options(p,*models) for p in (reference,fast)]
    results=[]
    for i,file in enumerate(plan['fixtures']):
        case=read(ROOT/file); row=case['row'];view=case['view']
        times=[[],[]]
        pairs={}
        for order in [(i%2,1-i%2),(1-i%2,i%2)]:
            for idx in order:
                start=monotonic()
                info,tables=engines[idx].decide(row,view,start+8.)
                times[idx].append(monotonic()-start)
                assert info['reason']=='changed' and info['move']==case['chosen'],(idx,info)
                current=(info,tables)
                if idx in pairs: assert current==pairs[idx]
                pairs[idx]=current
        (ia,ta),(ib,tb)=pairs[0],pairs[1]
        assert ia['move']==ib['move'] and ta.keys()==tb.keys() and ia['profiles']==ib['profiles']
        difference=max(abs(ia['values'][m]-ib['values'][m]) for m in ta)
        assert difference<=1e-9
        branches=0
        for m in ta:
            assert ta[m].keys()==tb[m].keys()
            for key,(move,mass) in ta[m].items():
                other,weight=tb[m][key]
                assert mass==weight and move==other,(file,m,key,move,other)
                branches+=1
        results.append(dict(file=file,move=ia['move'],branches=branches,largestValueDifference=difference,
                            oldSeconds=median(times[0]),fastSeconds=median(times[1])))
    ratio=median(r['fastSeconds']/r['oldSeconds'] for r in results)
    normal=[]
    for file in plan['fixtures']:
        case=read(ROOT/file)
        start=monotonic()
        info,_=engines[1].decide(case['row'],case['view'],start+.25)
        normal.append(dict(file=file,move=info['move'],reason=info['reason'],elapsed=monotonic()-start))
    passed=(ratio<=.90 and all(r['reason']=='changed' and r['elapsed']<=.26 for r in normal))
    report=dict(passed=passed,pairedMedianTimeRatio=ratio,oldMedian=median(r['oldSeconds'] for r in results),
                fastMedian=median(r['fastSeconds'] for r in results),conditionalBranches=sum(r['branches'] for r in results),
                normal=normal,results=results,referenceBinary=sha(reference),candidateBinary=sha(fast))
    save(folder/'fast-qualification.json',report)
    return report
