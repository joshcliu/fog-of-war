"""Seal the playable archive recipe, its RC2 control and two fresh paired panels."""
from pathlib import Path
import hashlib
import json

from benchmarks.v7_fresh_grid.register import PLANS, fresh_openings
from benchmarks.v8_private_reply_rc5 import build

ROOT=PLANS.parents[1]
JOB='sketch5-v8-private-reply-rc5-2026-11-27-v1'
AFTER='sketch5-v7-frontier-leaf-depth-forks-2026-11-27-v1'
FIRST=3124060121
PARENT=PLANS/'sketch5-v8-sighting-refinement-rc3-2026-11-25-v1.json'


def register():
    path=PLANS/(JOB+'.json')
    old=json.loads(PARENT.read_bytes())
    plan={k:old[k] for k in ('modelPython','stockfish','clock','frozenExperiment','resources','release',
                              'readinessAttempts','opponents','remoteHashes','hashes')}
    for f in [PARENT,ROOT/'scripts/remote_compute.py',*sorted(build.HERE.iterdir())]:
        if f.is_file():plan['hashes'][str(f.relative_to(ROOT))]=hashlib.sha256(f.read_bytes()).hexdigest()
    plan.update(id=JOB,after=AFTER,output='results/'+JOB,runner='benchmarks/v8_private_reply_rc5/study.py',
        bootstrapSeed=FIRST+740000,probeSeed=FIRST+750000,panels={},parentArchive=build.PARENT_SHA,
        hypothesis='RC2 uses the informed defender response on the priced candidate but chooses the comparison reply separately on each full board. Using the same private-view decision rule on the sibling may improve the value comparison that determines the current White move.',
        change='Group sampled rows by retained defender observation/action prefix, exact legal reply list and current private view. Choose a reply maximizing the sum of defender values weighted by the existing private world/action masses. Use that common move for the sibling branch, including when only one sighting is represented. Keep RC2 original informed/common pair, activation threshold, solver, shallow Stockfish, root sampler, clocks and Black v7. Use the existing one-second search window. No explicit move bonus, extra search window or oracle input.',
        motivation='In the fresh single-decision study White gained 2.5/48 points for combined priority and followups versus ordinary, but neither main effect passed. Global leaf-depth four scored 41/94 against 49.5/94 for shallow evaluation. This is a new information-set hypothesis, not a promotion of either failed fork arm.',
        qualification='Hash-check frozen RC2 sources, v7 archive and workers, verify RC5 archive reproducibility and member hashes, same Black binary, source contracts for identical observations and distinct menus/histories, and packaged fixed-work parity both seats. Play eight fresh safety games; require no forfeits and at least one actual expansion with a different private reply. Hold the field on failure and preserve all started games.',
        design='Per scored stage: 200 RC5 vs submitted v7, 200 matched designated v7 vs submitted v7, and 100 unchanged RC2 White vs submitted v7. The Black worker of all three is identical. Use the same openings, clocks (180+2) and player seeds per assigned seat; alternate seat for each matched opening. Each main panel is half standard-start independently seeded pairs and half new prescribed four-ply openings. Each pair is the resampling unit. Independent replication uses disjoint seeds and prescribed lines.',
        gates='At direct and repeat require at least 120/200 points for RC5, lower opening-paired 95% confidence bound on absolute score above 50%, positive RC5 minus designated v7 control overall, positive RC5 minus RC2 White, at least one changed-response expansion, and zero forfeits for every arm. Run repeat only after direct passes. Do not alter a running panel or submit automatically.',
        metrics='Record sibling opportunities, changed reply targets and expansions that actually opened a changed reply, private search timings and rounds, points by color, raw/paired intervals and results on prescribed vs natural starts.')
    lines=[]
    for offset in range(30):
        for line in fresh_openings(FIRST-10000+offset):
            if line not in lines:lines.append(line)
        if len(lines)>=103:break
    assert len(lines)>=103
    for i,(stage,openings,arms) in enumerate([('smoke',[[],*lines[100:103]],['candidate']),
            ('direct',lines[:50],['candidate','v7','parent']),('repeat',lines[50:100],['candidate','v7','parent'])]):
        plan['panels'][stage]=dict(firstSeed=FIRST+i*1000000,openings=openings,arms=arms,opponents=['v7'])
    with path.open('x') as f:json.dump(plan,f,indent=2);f.write('\n')


if __name__=='__main__':register()
