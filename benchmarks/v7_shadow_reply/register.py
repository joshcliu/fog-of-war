"""Register an outcome-blind, opening-disjoint test of shadow v7 reply forecasts."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
GAME='results/sketch5-v7-overnight-field-2026-11-24-v3/replicate'
ID='local-v7-private-shadow-replies-2026-11-27-v1'


def register():
    origins=defaultdict(dict)
    for file in sorted((ROOT/GAME).glob('v7-*-v7-*/spec.json')):
        s=json.loads(file.read_bytes())
        assert s['arm']=='ordinary' and s['opponent']=='v7' and s['mode']=='v7'
        origins[s['seed']][s['color']]=(s['opening'][:2], str((file.parent/'replay.json.gz').relative_to(ROOT)))
    trained, test, families=[],[],set()
    for seats in origins.values():
        if len(seats)!=2:
            continue
        family=tuple(seats['white'][0])
        if family in families:
            continue
        assert tuple(seats['black'][0])==family
        families.add(family)
        if len(trained)<32:
            trained.extend(seats[seat][1] for seat in ('white','black'))
        else:
            own_turn=4+(len(test)//2)%3
            for side, seat in enumerate(('white','black')):
                test.append(dict(source=seats[seat][1],seat=seat,family=' '.join(family),ply=2*(own_turn-1)+side))
        if len(test)==32:
            break
    assert len(test)==32 and len(trained)==32
    tail=json.loads((ROOT/'benchmarks/plans/local-v7-alias-fixed-tails-2026-11-27-v1.json').read_bytes())
    p=dict(id=ID,output='results/'+ID,brain=tail['parent'],engine=tail['stockfish'],model=tail['model'],
           particles=48,panel=6,seed=3374100001,bootstrapSeed=3374300001,priorGames=trained,test=test,
           question='Can a challenger forecast a particular defended reply before it moves by reconstructing the opposing private history and querying the frozen v7 source worker?',
           design='Take 32 prior v7-v7 archives in 16 opening families for simple move frequencies by ply. Next 16 disjoint opening families, one test origin in each color, rotating own turns 4/5/6. All archive starts had four externally chosen plies. Retain every scheduled origin and count missing or exhausted cases. Both forecasts get exactly the same seat-private history and proposed move. Give neither the next private view nor the opponent history, clock or seed. Sample up to 48 compatible full paths after each observation under legal-uniform hidden moves and a known start. At the decision, sample six weighted paths, replay the actual release-source v7 native opponent using hypothetical observations and its own historical actions from each path, four fixed refinement rounds, fixed synthetic 180 second bank, one seed per exact history, and cache identical transcripts. A terminal simulated world has no reply. A refused shadow contributes its legal-uniform mass. Both forecasts condition on there being a reply. With no paths, both use the ply prior. Controls blend the support-weighted uniform reply menu with 50% historical move frequencies restricted to that support. Challenger blends this control 50/50 with shadow votes. Floor both with a 2% distribution over 4,208 coordinate moves, including promotions. Ties sorted lexicographically. Score actual archived Linux replies post-prediction. Report all scores, path loss, color, top-1, and natural log loss, with paired opening bootstrap. These positions are held out from this study and have been used elsewhere in earlier research. Development estimates on previously diagnosed traps will be separate.',
           gate='At least 20 graded origins, ten whole opening families, >=75% with any nonrefused shadow response, mean log-loss reduction at least 0.08 nats per family and positive paired 95% lower bound. Passing qualifies terminal forks on changed private choices. No game points or playing promotion from prediction. Stop on illegal actions, failed source or invalid receipts; no rerolls.',
           resources='Local serialized diagnostic under compute_slot. Frozen model, CPU, release-source macOS v7 with four fixed rounds. Record total forecasting time including candidate history reconstruction. Separate timed Linux evaluation required.')
    files=[HERE/n for n in ('register.py','forecast.py','study.py')]
    files += [ROOT/f for f in trained+[c['source'] for c in test]]
    files += [ROOT/p[k] for k in ('brain','engine')] + list((ROOT/p['model']).glob('*.npz'))
    files += [ROOT/'vendor/mit-starter/referee.py',ROOT/'benchmarks/v7_alias_attack/local_check.py',
              ROOT/'benchmarks/v5_deadline_reserve/player.py',ROOT/'benchmarks/v6_tactical_sampler/server.py']
    p['pins']={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    with (ROOT/'benchmarks/plans'/(ID+'.json')).open('x') as f:
        json.dump(p,f,indent=2); f.write('\n')


if __name__=='__main__':
    register()
