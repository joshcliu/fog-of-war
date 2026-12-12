"""Freeze the playable candidate, full private-history inputs, comparator and new match seeds."""
from datetime import datetime,timezone
import json
from pathlib import Path
import random
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.build import ARCHIVE as ORIGINAL
from benchmarks.strategic_options.history_games import qualify_policy
from benchmarks.strategic_options.history_plans import HERE,MODEL,RATES,tracker,root_weights,weighted_solver
from benchmarks.strategic_options.playing_history_build import NAME,RUNTIME,helpers
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read,sha

ID='sketch5-history-plans-2026-11-17-rc1'


def main():
    panel=ROOT/'results/local-history-weighted-strategic-plans-2026-11-17-v1'
    assert read(panel/'review.json')['passed']
    root=ROOT/'results/local-history-plans-package-2026-11-17-v1';root.mkdir(exist_ok=False)
    native=Options(panel/'after.so',*model_paths())
    cases=[]
    for name,h in read(panel/'sealed.json').items():
        assert sha(panel/name)==h
        group=read(panel/name)
        if not group['rows']:continue
        path=ROOT/group['game'];case_plies={r['ply']:r for r in group['rows']}
        frames=read(path/'replay.json')['frames'];seat=group['seat'];prior=tracker(seat=='white');seen=-1
        for row in map(json.loads,(path/'candidate.jsonl').read_text().splitlines()):
            ply=row['ply']
            if ply not in case_plies:continue
            while seen<ply:seen+=1;prior.observe(frames[seen][seat])
            frozen=weighted_solver(native,root_weights(prior,row['roots']))
            gold,_=frozen.decide(row,frames[ply][seat],monotonic()+8.)
            keys=('move','source','error','ply','endpoint','digest','roots','kingGuard')
            cases.append(dict(row={k:row[k] for k in keys},side=seat,opening=group['opening'],
                              views=[f[seat] for f in frames[:ply+1]],baseMove=case_plies[ply]['actions']['uniform']['move'],
                              referenceMove=gold['move']))
    assert len(cases)==26
    inputs=root/'private-fixtures.json';write_new(inputs,cases)
    # Exercise the actual Python module against the Mac binary; the Linux library is built from source on Sketch5.
    pkg=root/'mac-module';pkg.mkdir()
    files={'options.so':panel/'after.so','option_policy.py':HERE/'policy.py','options-odds.json':model_paths()[0],
           'options-head.json':model_paths()[1],'options-king-model.json':MODEL,'options-king-rates.json':RATES,
           'playing_history.py':HERE/'playing_history.py'}
    for n,file in files.items():(pkg/n).write_bytes(file.read_bytes())
    (pkg/'weighted_options.py').write_bytes(helpers())
    module=qualify_policy(pkg,cases)
    passed=(sum(r['complete'] for r in module)>=.8*len(module) and
            len({r['opening'] for r in module if r['complete'] and r['choice']!=r['baseMove']})>=4)
    write_new(root/'module-parity.json',dict(passed=passed,cases=module))
    assert passed
    parentplan=ROOT/'benchmarks/plans/sketch5-strategic-options-fast-2026-11-17-rc1-audit2.json'
    old=read(parentplan);p={k:old[k] for k in ('resources','clocks','maxGameSeconds','wallSeconds','python','rosterPlan')}
    original=ROOT/old['qualifiedStudy']/ORIGINAL
    assert sha(original)==old['expectedArchive']
    hashes=dict(old['hashes'])
    for f in [parentplan,inputs,panel/'review.json',panel/'parity.json',panel/'sealed.json',root/'module-parity.json',
              MODEL,RATES,*model_paths(),*[ROOT/n for n in RUNTIME],*[HERE/n for n in
              ('history_plans.py','history_games.py','history_panel.py','history-plans-design.json','reply_material.hpp',
               'playing_history.py','playing_history_build.py','register_history.py')]]:
        hashes[str(f.relative_to(ROOT))]=sha(f)
    games=[]
    for op,stage,base,arms in [('frozen','safety',844157101,['option']),('frozen','population',844157201,['option','uniform']),
                              ('auxiliary','population',844157301,['option','release']),('misty-opening','population',844157401,['option','release'])]:
        for seed in range(base,base+(4 if stage=='safety' else 12)):
            for color in ('white','black'):
                for arm in arms:
                    games.append(dict(stage=stage,opponent=op,seed=seed,color=color,arm=arm,id=f'{arm}-{stage}-{op}-{seed}-{color}'))
    seeds={g['seed'] for g in games}
    for file in (ROOT/'benchmarks/plans').glob('*.json'):
        if '844157' in file.read_text():
            existing=read(file)
            if isinstance(existing,dict):assert not any(isinstance(g,dict) and g.get('seed') in seeds for g in existing.get('games',[]))
    random.Random(844157501).shuffle(games)
    assert len(games)==len({g['id'] for g in games})==152
    p.update(id=ID,output='results/'+ID,registeredAt=datetime.now(timezone.utc).isoformat(),
             runner='benchmarks/strategic_options/history_games.py',fixtures=str(inputs.relative_to(ROOT)),wireSeed=844157601,
             hashes=hashes,remoteHashes={old['archives']['release']:old['remoteHashes'][old['archives']['release']],
                                         str(original.relative_to(ROOT)):old['expectedArchive']},
             archives=dict(release=old['archives']['release'],uniform=str(original.relative_to(ROOT))),
             labels=dict(option=NAME,release=old['labels']['release'],uniform=old['labels']['option']),
             games=games,qualification='Standalone opt-in Linux v5 descendant with whole-private-history weights and post-defense leaf. On the frozen 26 private positions at least 80% complete within 250 ms (+10 ms timer tolerance), every timed completed choice and value matches fixed work, and >=4 distinct openings differ from the uniform original. Failure stops with zero games. Check wire parity off and on before safety.',
             matchGate='8 clean safety games precede all 144 normal games. Require >=15/24 against v5, at least as many as the frozen uniform planner on the same v5 seeds, >=12/24 each against Auxiliary and Misty Opening and >=matched v5 total vs those two. Require both first and conditional next moves actually changed in >=4 normal games and zero forfeits/audit errors. Confirmation, replication and independent population checks precede any default.')
    write_new(ROOT/'benchmarks/plans'/(ID+'.json'),p)
    print(ID,len(games),sum(r['complete'] for r in module),'of',len(cases),'Mac transfer fixtures complete')


if __name__=='__main__':
    with compute_slot('freeze matched history-plan Linux study after standalone module verification'):
        main()
