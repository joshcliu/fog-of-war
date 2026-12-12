"""Register the telemetry repair, check noninterference, then score previously unused openings."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, write
from benchmarks.v7_shadow_reply import fork_check, verify_reader

ID='local-v7-private-shadow-forks-2026-11-27-v2'
PLANS=ROOT/'benchmarks/plans'
HERE=Path(__file__).resolve().parent


def register():
    first=PLANS/'local-v7-private-shadow-forks-2026-11-27-v1.json'
    p=json.loads(first.read_bytes())
    closed=ROOT/p['output']
    receipts=[json.loads(q.read_bytes()) for q in sorted(closed.glob('*/receipt.json'))]
    assert len(receipts)==14 and not (closed/'result.json').exists()
    fault=closed/'failure-review.json'
    assert fault.exists() and json.loads(fault.read_bytes())['stoppedIndex']==14
    previous=json.loads((PLANS/'local-v7-private-shadow-replies-2026-11-27-v1.json').read_bytes())
    used={tuple(r['family'].split()) for r in previous['test']+p['test']}
    used.update(tuple(json.loads((ROOT/f).with_name('spec.json').read_bytes())['opening'][:2]) for f in previous['priorGames'])
    panel=ROOT/'results/sketch5-v8-sighting-refinement-rc3-2026-11-25-v1/direct'
    pairs=defaultdict(dict)
    for f in sorted(panel.glob('direct-v7-*-v7-*/spec.json')):
        s=json.loads(f.read_bytes())
        if len(s['opening'])!=4:continue
        assert s['arm']==s['opponent']=='v7'
        pairs[s['seed']][s['color']]=(tuple(s['opening'][:2]), str((f.parent/'replay.json.gz').relative_to(ROOT)))
    test=[]
    for pair in pairs.values():
        if len(pair)!=2:continue
        family=pair['white'][0]
        if family in used:continue
        assert family==pair['black'][0]
        used.add(family)
        for seat in ('white','black'):
            n=len(test)
            test.append(dict(source=pair[seat][1],family=' '.join(family),seat=seat,
                             prefixSeed=3378100001+2048*n,shadowSeed=3378600001+2048*n))
        if len(test)==24:break
    assert len(test)==24
    fixture=p['test'][14].copy()
    p.update(id=ID,output='results/'+ID,reader='.build/local-v7-shadow-reader-20261127-v2/brain',
        engineeringFixture={'source':fixture['source'],'seat':fixture['seat']},
        fixtureOwnMoves=12,verificationSeeds=[3379000001,3379000003,3379000005,3379000007],
        fixtureOutput='results/local-v7-shadow-reader-qualification-2026-11-27-v2',
        test=test,seed=3379200011,
        amendment='The original stopped on origin 15 before selection. Preserve all 14 closed receipts and the failure. This is an independent replacement with entirely new seeds and 12 disjoint four-ply opening families vs frozen v7. Only change to measurement is making the read-only feature menu optional when no positive native root mass is linked to the active solver object; on those turns keep v7’s ordinary choice. Never silently assign proxy mass. First check native choice, strategy, roots, expansions and iterations against uninstrumented release-source v7 under four unused engineering seeds on the failure history. Record all unsupported events. If a check fails stop. Same private scorer, selection window, clocks, tails and gates. No pooling.')
    files=[first,fault,HERE/'repair.py',HERE/'verify_reader.py',HERE/'build_reader.py',HERE/'menu_support.hpp',
           HERE/'fork_check.py',HERE/'selector.py',HERE/'forecast.py',HERE/'study.py',ROOT/p['reader'],
           ROOT/p['brain'],ROOT/p['engine'],ROOT/fixture['source'],ROOT/'benchmarks/v7_target_response/menu.hpp',
           ROOT/'benchmarks/greek_gift_model/expert_choice_study.py',ROOT/'benchmarks/v7_alias_attack/local_check.py',
           ROOT/'vendor/mit-starter/referee.py']
    files+=list((ROOT/p['model']).glob('*.npz'))+[ROOT/r['source'] for r in test]
    p['pins']={str(f.relative_to(ROOT)):digest(f) for f in files}
    write(PLANS/(ID+'.json'),p)


def run():
    p=json.loads((PLANS/(ID+'.json')).read_bytes())
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    with compute_slot(ID):
        out=ROOT/p['fixtureOutput'];out.mkdir(exist_ok=False)
        verified=verify_reader.verify(p)
        write(out/'release-parity.json',verified)
        fork_check.run(p)


if __name__=='__main__':
    if sys.argv[1:] == ['register']:register()
    else:run()
