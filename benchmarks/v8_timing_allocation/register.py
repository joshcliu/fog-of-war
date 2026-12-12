"""Preregister a bounded timing search and reserve disjoint qualification panels."""
import json
from unittest.mock import patch
from benchmarks.v8_sighting_preparation import register as parent
from benchmarks.v8_timing_allocation import build

JOB='sketch5-v8-combined-timing-2026-11-24-v1'
PLAN=parent.openings.PLANS/(JOB+'.json')
FIRST=439100001


def register():
    p=json.loads(parent.PLAN.read_bytes())
    for key in ('ablation','endpoint','design','question','qualification','operations'):
        del p[key]
    p.update(id=JOB,output='results/'+JOB,runner='benchmarks/v8_timing_allocation/study.py',
        after=parent.JOB,bootstrapSeed=FIRST+710001,probeSeed=FIRST+750001,
        question='Can bank-dependent spending on the current choice or the next private observation raise the combined player to 60 percent?',
        design='The same fast updater, sighting score, Tactical 32, carried tree, Stockfish and preparation in all four arms. Control is exact frozen RC1. The other three use identical compiled code and identical additional wall allowance. Add at most one second, ramping linearly from zero at 45s of bank after belief update to 1.0 at 150s, capped by headroom before the hard deadline with 0.4s reserve. Current puts it into the native loop including its 10% settling phase. Next puts it into planning after sealing the move. Adaptive allocates (matched prepared nodes+1)/(prior prepared nodes+2) of the extra allowance to next and the rest to current using only the new private observation and carried tree. Existing clock eligibility applies. No changes to the number or weights of compatible boards or the move selection rule.',
        selection='Compare RC1, current, next and adaptive on identical 40 opening/seed blocks in both seats versus submitted v7. Require zero forfeits in a treatment and control, >=44/80 and >=2 points above RC1 on the same games. Lock at most one, highest points with prior tie order adaptive, current, next. Preserve its exact Linux archive before fresh qualification. All tuning results are exploratory.',
        qualification='Fresh direct and fresh repeat each require >=120/200, seed/opening-paired 95% lower bound above .50 and zero forfeits. Between them play each of v6, Misty v4 and the greedy rules opponent with both frozen finalist and ordinary v7 on 20 matched openings in both colors. Equal-weight field difference must have positive lower 95% bound, nonnegative mean versus every opponent, zero forfeits. Report intervals including whether they clear 60% directly. No automatic submission.',
        operations='Six Linux playing checks, one per color for each novel treatment. Verify hash, online timing activation, deadline and mobility safeguards, shared beliefs and package parity. All stages preregistered, source and compute locked, up to 14 qualified CPU lanes with pregame readiness. Isolate failures and retain played games. Stop further stages at a missed gate.',
        panels={})
    configs=[
        ('smoke',1,0,list(build.POLICIES),['v7']),
        ('tune',20,20,['combined',*build.POLICIES],['v7']),
        ('direct',50,50,['winner'],['v7']),
        ('transfer',0,20,['winner','v7'],['v6','misty','greedy']),
        ('repeat',50,50,['winner'],['v7'])]
    used=set()
    lines=[]
    with patch.object(parent.openings,'TARGET',PLAN):
        for n in range(16):
            for line in parent.openings.fresh_openings(FIRST-10000+n):
                if tuple(line) not in used:
                    lines.append(line)
                    used.add(tuple(line))
    start=0
    for n,(name,natural,varied,arms,rivals) in enumerate(configs):
        panel=lines[start:start+varied]; start+=varied
        assert len(panel)==varied
        p['panels'][name]=dict(natural=natural,openings=panel,arms=arms,opponents=rivals,firstSeed=FIRST+1000000*n)
    for f in [parent.PLAN,*sorted(build.HERE.glob('*.py')),*sorted(build.HERE.glob('*.hpp')),*sorted(build.HERE.glob('*.cpp'))]:
        p['hashes'][str(f.relative_to(parent.ROOT))]=parent.digest(f)
    if PLAN.exists():
        assert p==json.loads(PLAN.read_bytes())
    else:
        with PLAN.open('x') as f:
            json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__':
    register()
