"""Freeze working private fixtures, package inputs and 128 matched Linux games."""
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.build import NAME
from benchmarks.strategic_options.survey import DESIGN, HERE, model_paths
from benchmarks.submission_composition.study import read,sha

ID='sketch5-strategic-options-2026-11-17-rc1'


def write_new(path,data):
    with path.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')


def fixture(local):
    for name,digest in read(local/'sealed.json').items():
        assert sha(local/name)==digest
        g=read(local/name)
        if not g['selected']:continue
        item=g['selected'];chosen=item['info']['move']
        branches=item['tables'][chosen]
        if not branches:continue
        views,(second,mass)=max(branches.items(),key=lambda kv:kv[1][1])
        with (ROOT/g['game']/'candidate.jsonl').open() as f:
            row=next(r for r in map(json.loads,f) if r['ply']==item['ply'])
        keys=('move','source','error','ply','endpoint','digest','roots','kingGuard')
        # This branch is counterfactual. Use a synthetic permissive guard to test the
        # lookup independently. Real games exercise the real next-turn guard.
        nxt=row['ply']+2
        ng=dict(ply=nxt,endpoint=nxt,digest='fixture',source='search',error=None,move=second,
                kingGuard=dict(endpoint=nxt,digest='fixture',worlds=1,completed=True,counts={second:[1,0]}))
        return dict(row={k:row[k] for k in keys},view=item['privateView'],chosen=chosen,values=item['info']['values'],
                    nextViews=views.split('|'),nextGuard=ng,nextMove=second,mass=mass,
                    origin=g['game'],file=name,sealed=digest)
    raise ValueError('missing qualified private fixture')


def register():
    design=read(DESIGN)
    local=ROOT/'results'/design['id']
    assert read(local/'review.json')['passed'] and read(local/'mechanics.json')['matchedIndependentOracle']
    fp=local/'package-fixture.json'
    write_new(fp,fixture(local))
    base=read(ROOT/'benchmarks/plans/sketch5-king-support-games-2026-11-17-rc1-package2.json')
    p={k:base[k] for k in ('resources','clocks','maxGameSeconds','wallSeconds','python','rosterPlan')}
    hashes=dict(base['hashes'])
    odds,head=model_paths()
    for path in [odds,head,local/'review.json',local/'mechanics.json',local/'sealed.json',fp,DESIGN,
                 ROOT/'native/belief.cpp',ROOT/'benchmarks/contextual_search/history.cpp',
                 *(HERE/n for n in ('build.py','games.py','register.py','policy.py','survey.py','verify.py','options.cpp'))]:
        hashes[str(path.relative_to(ROOT))]=sha(path)
    for n,h in hashes.items():assert sha(ROOT/n)==h,n
    games=[]
    for stage,opp,key,arms in [('safety','frozen','safety',['option']),('population','frozen','v5',['option']),
                              ('population','auxiliary','auxiliary',['option','release']),
                              ('population','misty-opening','opening',['option','release'])]:
        low=design['seeds'][key]
        for seed in range(low,low+(4 if stage=='safety' else 12)):
            for color in ('white','black'):
                for arm in arms:
                    games.append(dict(stage=stage,opponent=opp,seed=seed,color=color,arm=arm,
                                      id=f'{arm}-{stage}-{opp}-{seed}-{color}'))
    seeds={g['seed'] for g in games}
    for path in (ROOT/'benchmarks/plans').glob('*.json'):
        content=path.read_text()
        if '844117' in content:
            old=json.loads(content)
            if isinstance(old,dict):
                assert not any(g.get('seed') in seeds for g in old.get('games',[]) if isinstance(g,dict)),path
    assert len(games)==len({g['id'] for g in games})==128
    random.Random(844117501).shuffle(games)
    release=base['archives']['release']
    p.update(id=ID,runner='benchmarks/strategic_options/games.py',registeredAt=datetime.now(timezone.utc).isoformat(),
             output='results/'+ID,hashes=hashes,remoteHashes={release:base['remoteHashes'][release]},
             fixture=str(fp.relative_to(ROOT)),odds=str(odds.relative_to(ROOT)),head=str(head.relative_to(ROOT)),
             archives=dict(release=release),labels=dict(option=NAME,release=base['labels']['release']),
             wireSeed=844117601,intervention=design,clockPolicy='Native v5 gets its original search deadline. Use up to 250 ms of its actual remaining turn slack, discarding a late recommendation.',
             games=games)
    write_new(ROOT/'benchmarks/plans'/(ID+'.json'),p)
    print(ID,len(games),'games')


if __name__=='__main__':
    with compute_slot('freeze strategic option and control validation seeds'):
        register()
