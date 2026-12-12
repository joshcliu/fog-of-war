"""Register the RC2 comparison and a disjoint replication before any play."""
from pathlib import Path
import json
from unittest.mock import patch
from benchmarks.v8_color_sighting import register as previous
from benchmarks.v8_sighting_refinement import build

HERE=Path(__file__).resolve().parent
JOB='sketch5-v8-sighting-refinement-rc3-2026-11-25-v1'
FIRST=476100001
PLAN=previous.openings.PLANS/(JOB+'.json')


def register():
    old=json.loads(previous.PLAN.read_bytes())
    keys=('modelPython','stockfish','clock','frozenExperiment','resources','release','readinessAttempts','opponents','remoteHashes','hashes')
    p={k:old[k] for k in keys}
    assert old['candidateSha']==build.PARENT_SHA
    p.update(id=JOB,output='results/'+JOB,after='sketch5-v8-exchange-plan-2026-11-25-v1',
             runner='benchmarks/v8_sighting_refinement/study.py',bootstrapSeed=FIRST+740000,probeSeed=FIRST+750000,panels={},
             hypothesis='An expansion directed by opponent sighting occasionally adds a defense late in the ordinary search. Additional solver passes on that tree may improve the private policy before it is played. On 100 historical RC2 White games, 674 of 4646 searched decisions added such a reply.',
             intervention='After original settling, White buys extra solver time only if at least one sight-directed expansion succeeded. The maximum is 0.25 seconds times clamp((remaining bank minus 45)/105,0,1), clipped to leave one second of publication slack before the hard deadline. Fixed rounds skip the extension. Preserve ordinary purification and common random draw. Black runs submitted v7.',
             design='At each scored stage compare RC3 in 200 games, submitted v7 in 200 and unchanged RC2 as White in 100. All opponent seats are submitted v7. Player seeds, opening and colors are matched. Half standard initial positions with independently seeded play and half novel four-ply prefixes. The RC2 Black worker is byte-identical to v7 and has no additional control arm.',
             gates='Freeze package and worker hashes on Sketch5 before play. Require native time contracts, archive integrity, fixed-work parity in both seats, four clean smoke games and at least one paid refinement. Require 120/200 candidate points, opening-paired 95% lower absolute score bound over 50%, positive matched White points versus RC2, and zero forfeits across the stage. Repeat the same gates on independent openings with the identical archive. Stop at the first failed gate and retain every started game.',
             reporting='Log newly directed expansions, budget after the normal settle, extra completed passes, seconds charged and changes in native selection at the same random draw. Report raw and paired scores by seat and opening type. Asynchronous wall-clock runs can differ before the treatment activates. No change to the submitted bot.')
    p['resources']=dict(p['resources'],maximumWorkers=48)
    lines=[]
    with patch.object(previous.openings,'TARGET',PLAN):
        for offset in range(20):
            for line in previous.openings.fresh_openings(FIRST-10000+offset):
                if line not in lines: lines.append(line)
            if len(lines)>=101: break
    assert len(lines)>=101
    for i,(stage,group,arms) in enumerate([('smoke',[[],lines[100]],['candidate']),
             ('direct',lines[:50],['candidate','v7','parent']),('repeat',lines[50:100],['candidate','v7','parent'])]):
        p['panels'][stage]=dict(firstSeed=FIRST+i*1000000,openings=group,arms=arms,opponents=['v7'])
    for f in [previous.PLAN,*(f for f in HERE.iterdir() if f.is_file())]:
        p['hashes'][str(f.relative_to(previous.ROOT))]=build.parent.sha(f.read_bytes())
    previous.save(PLAN,p)
    print(PLAN.relative_to(previous.ROOT))


if __name__=='__main__':
    register()
