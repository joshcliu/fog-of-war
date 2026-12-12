"""Freeze the 52 announced matches only after the hash-verified speed qualification."""
from pathlib import Path
import sys
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_composition.study import read,save,sha

BUILD='sketch5-compiled-reach-build-2026-11-14-rc1'
STUDY='sketch5-compiled-reach-games-2026-11-14-rc1'


def register():
    base=Path('results')/BUILD
    archive=base/'fogitos-compiled-reach-rc1.zip'
    qualification=read(ROOT/base/'qualification.json')
    assert qualification['passed'] and qualification['fixedGraphParity'] and qualification['mutationSnapshots']==14
    assert qualification['archive']==sha(ROOT/archive)
    design='benchmarks/plans/compiled-reach-solver-rc1.json'
    study=read(ROOT/design)
    protocol=read(ROOT/'benchmarks/plans/sketch5-opponent-slip-games-2026-11-14-rc1.json')
    protocol.update(id=STUDY,output='results/'+STUDY,registeredAt=datetime.now(timezone.utc).isoformat(),
                    archive=str(archive),archiveSha256=qualification['archive'],hypothesis=study['mechanism'],
                    selectionRule=study['strength'],exclusionRule='Only the compiled reach solver changes.')
    pins={n:h for n,h in protocol['hashes'].items() if 'opponent-slip' not in n and 'opponent_slip/' not in n}
    extra=[str(archive),str(base/'qualification.json'),design,'benchmarks/compiled_reach/review.py',
           'benchmarks/compiled_reach/register_games.py']
    pins.update({name:sha(ROOT/name) for name in extra})
    protocol['hashes']=pins
    for g in protocol['games']:
        first=study['seeds']['safety' if g['stage']=='safety' else 'normal'][int(g['opponent']=='misty-opening')]
        old=115310001 if g['stage']=='safety' else 115320001
        if g['opponent']=='misty-opening':
            old+=100
        new=first+g['seed']-old
        g['id']=g['id'].replace(str(g['seed']),str(new))
        g['seed']=new
    assert len({g['id'] for g in protocol['games']})==52
    save(ROOT/'benchmarks/plans'/(STUDY+'.json'),protocol)


if __name__=='__main__':
    register()
