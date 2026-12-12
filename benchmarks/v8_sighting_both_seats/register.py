"""Freeze an independent, crossed comparison before either color plays."""
import json
from pathlib import Path
from unittest.mock import patch

from benchmarks.v8_sighting_both_seats import package
from benchmarks.v8_sighting_refinement import register as rc3

HERE=Path(__file__).resolve().parent
ROOT=package.ROOT
openings=rc3.previous.openings
JOB='sketch5-v8-sighting-both-seats-2026-11-25-v1'
PLAN=openings.PLANS/(JOB+'.json')
FIRST=482100001


def register():
    old=json.loads(rc3.PLAN.read_bytes())
    keys=('modelPython','stockfish','clock','frozenExperiment','resources','release','readinessAttempts','opponents','remoteHashes','hashes')
    p={k:old[k] for k in keys}
    p.update(id=JOB,after=rc3.JOB,output='results/'+JOB,runner='benchmarks/v8_sighting_both_seats/study.py',
             bootstrapSeed=FIRST+740000,probeSeed=FIRST+750000,panels={},
             packages={arm:package.build(arm,ROOT/'dist/research') for arm in package.NAMES},
             hypothesis='The same conditional search refinement can benefit either seat. The earlier negative estimate for Black measured sighting alone versus the fast filter on prescribed openings.',
             design='100 new opening/seed blocks per qualification stage. Each block has candidate, sighting-only and submitted v7 in each color, all facing submitted v7. Half natural, half novel four-ply starts. Same player seeds across arms in each seat. Shuffle the six fixtures together across the panel. Use identical frozen RC3 native code, exact updater, per-seat v7 models, actual seat, bank taper, clocks, and tree settings for candidate and sighting-only.',
             analysis='Primary Black contrasts are candidate minus sighting-only and candidate minus submitted v7 in Black. Report the corresponding White contrasts and White-minus-Black paired interactions with 95% intervals resampling complete opening/seed blocks. Report raw points, natural and prescribed openings, and activation and move-change rates by seat. Descriptive intervals. Wide intervals permit inconclusive results.',
             gates='Verify frozen package and worker hashes, fixed-work agreement by seat and active route, then two starts with both seats and both experimental builds (8 unscored games). Require no forfeits and observed paid refinement on each candidate seat. After 600 scored games, advance at 120/200 candidate points with paired lower score bound above 50%, positive total matched refinement gain, positive Black gain over v7 and zero forfeits across all arms. Apply the same gates to a disjoint repeat. Stop on failed gate or infrastructure errors. Do not change the running White-only study.')
    p['remoteHashes'][str(package.SOURCE.relative_to(ROOT))]=package.SOURCE_SHA
    for f in [rc3.PLAN,*sorted(HERE.glob('*.py'))]:
        p['hashes'][str(f.relative_to(ROOT))]=package.sha(f.read_bytes())
    lines=[]
    with patch.object(openings,'TARGET',PLAN):
        for i in range(20):
            for line in openings.fresh_openings(FIRST-10000+i):
                if line not in lines: lines.append(line)
            if len(lines)>=101:break
    assert len(lines)>=101
    for i,(stage,group,arms) in enumerate([('smoke',[[],lines[100]],['candidate','parent']),
          ('direct',lines[:50],['candidate','parent','v7']),('repeat',lines[50:100],['candidate','parent','v7'])]):
        p['panels'][stage]=dict(firstSeed=FIRST+1000000*i,openings=group,arms=arms,opponents=['v7'])
    rc3.previous.save(PLAN,p)
    print(PLAN.relative_to(ROOT),p['packages'])


if __name__=='__main__':
    register()
