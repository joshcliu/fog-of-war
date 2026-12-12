"""Register the development panel using only private decisions and their recorded work."""
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compiled_reach.frozen_guard_audit import private_alternative
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

def main():
    job='sketch5-private-survival-witness-2026-11-18-v1'
    out=ROOT/'results/local-private-survival-inputs-2026-11-18-v1'
    out.mkdir()
    source=ROOT/'results/sketch5-fast-material-games-2026-11-18-v1'
    cases=[]; pins={}; receipts=[]
    for game in sorted((source/'memory').glob('population-frozen-*')):
        folder=game/'game'
        records=[json.loads(s) for s in (folder/'opponent.jsonl').read_text().splitlines()]
        choice=None
        for r in records:
            if (r.get('kingGuard') or {}).get('completed'):
                other=private_alternative(r)
                if other!=r['move']:
                    choice=(r,other);break
        if not choice:continue
        i=len(cases);r,b=choice;k=r['ply']
        launch=read(folder/'opponent.launch.json')
        assert launch['candidate']==read(source/'protocol.json')['labels']['release']
        # Copy only the relevant seat's observation strings, its actions, and its recorded runtime.
        color='white' if k%2==0 else 'black'
        frames=read(folder/'replay.json')['frames'][:k+1]
        own={str(x['ply']):x['move'] for x in records if x['ply']<k}
        turns={str(x['ply']):dict(digest=x['digest'],steps=[s['steps'] for s in x['slices']],
                                    worlds=x['currentWorlds']) for x in records if x['ply']<=k}
        case=dict(side=color,seed=launch['seed'],choices=[r['move'],b],ownMoves=own,turns=turns,
                  observations=[f[color] for f in frames])
        path=out/f'case-{i:02}.json';save(path,case);key=str(path.relative_to(ROOT))
        cases.append(key);pins[key]=sha(path)
        receipts.append(dict(case=i,game=game.name,side=color,ply=k,sourceTrace=sha(folder/'opponent.jsonl'),
            sourceReplay=sha(folder/'replay.json'),sourceLaunch=sha(folder/'opponent.launch.json')))
    assert len(cases)==9
    save(out/'selection.json',receipts)
    files=['benchmarks/survival_value/'+n for n in ('private_continuation.py','witness.rs','witness_patch.py','witness_probe.py','witness_study.py','register.py')]
    files+=['research/full_menu_player.py','benchmarks/compute_slot.py','benchmarks/continual_search/resources.py',
            'benchmarks/compiled_reach/frozen_guard_audit.py','benchmarks/submission_composition/study.py',
            'benchmarks/opponent_slip/native.py','vendor/mit-starter/referee.py','vendor/mit-starter/uniform_random.py',
            str((out/'selection.json').relative_to(ROOT))]
    player='results/local-full-menu-search-fit-2026-11-16-v1/player.json'
    archive='results/sketch5-fogitos-v5-release-2026-11-07-v1/fogitos-v5.zip'
    files.append(player)
    p=dict(id=job,registeredAt=datetime.now(timezone.utc).isoformat(),runner='benchmarks/survival_value/witness_study.py',
           probe='benchmarks/survival_value/witness_probe.py',python='.build/misty-system-allocator-v1/venv/bin/python',
           rustBase='.build/misty-5ba2c31-v1',archive=archive,player=player,cases=cases,output='results/'+job,
           maxLinks=2000000,drawSeed=132502301,rolloutSeed=132502401,querySeconds=.4,futurePlies=3,minimumAdvantage=.03,
           resources=dict(read(source/'protocol.json')['resources'],maximumWorkers=9),
           hypothesis='A bounded provenance link on V5’s existing boards can supply paired live private histories at disagreements. Forced action plus three sampled plies use the pre-existing private learned policy, exact referee terminals, and both private critic heads at the cutoff.',
           diagnostic='All nine known development games with any disagreement, first such turn per game. No selection by outcome. Original archived private update grants, fixed work per slice, same native cap/order/seed, identical drawn indices. The first witness per merged board is a feasible scenario and has no claim to be a draw from the posterior over histories.',
           selection='Return the original move unless at least 75% of this panel and at least four worlds complete before 400ms, and the paired estimated gain exceeds 0.03 even assigning missing planned worlds a -1 difference. Pay full history reconstruction, rollouts, native query and branching cache setup. All receipts beyond the clock are diagnostic only.',
           gate='Development only. Require baseline equality at every recorded endpoint, at least 24 timely pairs on seven of nine positions, two genuinely different published moves, median native update ratio <=1.25, every process below 2GiB RSS, no overflow of the bounded link store. No alternative seeds or full games after failure. Passing still requires fresh 32-family terminal comparisons before a playing screen.',
           remoteHashes={archive:sha(ROOT/archive)},hashes={**pins,**{n:sha(ROOT/n) for n in files}})
    save(ROOT/'benchmarks/plans'/(job+'.json'),p)
    print([(r['side'],r['ply']) for r in receipts])
if __name__=='__main__':
    with compute_slot('register private survival development'):main()
