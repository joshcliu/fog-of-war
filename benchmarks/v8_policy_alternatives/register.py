"""Seal fresh strength fixtures separately from the private replay comparison."""
import json
from unittest.mock import patch
from benchmarks.v8_policy_alternatives.design import PROBE,RUN,ROOT,HERE,digest
from benchmarks.v8_timing_allocation import register as previous

PLAN=previous.parent.openings.PLANS/(RUN+'.json')
FIRST=449100001


def register():
    p=json.loads(previous.PLAN.read_bytes())
    diagnostic=json.loads(PROBE.read_bytes())
    for k in ('design','operations','selection','qualification','question'):
        p.pop(k)
    p.update(id=RUN,output='results/'+RUN,runner='benchmarks/v8_policy_alternatives/playing.py',
             after=previous.JOB,bootstrapSeed=FIRST+700111,probeSeed=FIRST+700222,panels={},
             diagnosticCases=diagnostic['diagnosticCases'],design=diagnostic['design'],
             activation=diagnostic['gates'],qualification=diagnostic['screen'],
             transfer='On 20 fresh opening pairs compare both submitted v7 and the locked candidate against v6, Misty v4 and greedy. Require equal-opponent paired lower 95% bound above zero, nonnegative gain for each opponent and zero forfeits. Repeat the direct threshold with fresh openings and the identical archive. Report matched bootstrap intervals on opening/seed pairs.',
             resources=dict(p['resources'],maximumWorkers=14))
    lines=[]
    with patch.object(previous.parent.openings,'TARGET',PLAN):
        for j in range(20):
            for line in previous.parent.openings.fresh_openings(FIRST-8500+j):
                if line not in lines: lines.append(line)
    pos=0
    arms=['filter','initial','settled','both']
    for i,(name,n,v,modes,opps) in enumerate([
        ('smoke',1,0,arms,['v7']),('screen',20,20,arms,['v7']),('direct',50,50,['winner'],['v7']),
        ('transfer',0,20,['winner','v7'],['v6','misty','greedy']),('repeat',50,50,['winner'],['v7'])]):
        roster=lines[pos:pos+v];pos+=v
        assert len(roster)==v
        p['panels'][name]=dict(natural=n,openings=roster,firstSeed=FIRST+1000000*i,arms=modes,opponents=opps)
    for f in [PROBE,previous.PLAN,*[f for f in HERE.iterdir() if f.is_file()]]:
        p['hashes'][str(f.relative_to(ROOT))]=digest(f)
    if PLAN.exists():assert json.loads(PLAN.read_bytes())==p
    else:
        with PLAN.open('x') as f:json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__':register()
