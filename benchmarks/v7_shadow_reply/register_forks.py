"""Seal a fresh private-action test after the reply forecast cleared qualification."""
from collections import defaultdict
import json
from pathlib import Path

from benchmarks.v7_alias_attack.local_check import ROOT, digest
from benchmarks.v7_shadow_reply.register import GAME, ID as FORECAST_ID

ID='local-v7-private-shadow-forks-2026-11-27-v1'
HERE=Path(__file__).resolve().parent


def register():
    plan_file=ROOT/'benchmarks/plans'/(FORECAST_ID+'.json')
    prev=json.loads(plan_file.read_bytes())
    closed=ROOT/prev['output']/'result.json'
    assert json.loads(closed.read_bytes())['summary']['qualifies']
    excluded={tuple(json.loads((ROOT/f).with_name('spec.json').read_bytes())['opening'][:2])
              for f in prev['priorGames']+[r['source'] for r in prev['test']]}
    paired=defaultdict(dict)
    for path in sorted((ROOT/GAME).glob('v7-*-v7-*/spec.json')):
        s=json.loads(path.read_bytes())
        assert s['opponent']=='v7' and s['mode']=='v7' and s['arm']=='ordinary'
        paired[s['seed']][s['color']]=(tuple(s['opening'][:2]),str((path.parent/'replay.json.gz').relative_to(ROOT)))
    test=[]
    for seats in paired.values():
        if len(seats)!=2:
            continue
        family=seats['white'][0]
        if family in excluded:
            continue
        assert family==seats['black'][0]
        excluded.add(family)
        for seat in ('white','black'):
            n=len(test);test.append(dict(seat=seat,source=seats[seat][1],family=' '.join(family),
              prefixSeed=3376100001+2048*n,shadowSeed=3376600001+2048*n))
        if len(test)==24:
            break
    assert len(test)==24
    p={k:prev[k] for k in ('brain','engine','model','particles','panel')}
    p.update(id=ID,output='results/'+ID,reader='.build/local-v7-target-policy-gradient-20261127/brain',
        test=test,ownTurns=[4,7],seed=3377300001,
        design='First 12 unused paired opening families from the v7-v7 archive. Four forced plies occurred before enrollment. For each original mover, replay its own private observations, bank, and archived own moves. On own turns 4 through 7 obtain ordinary v7 choice and read-only root menu from release-source at four fixed rounds. Compare all menu moves on up to six weighted complete compatible paths, maintained at a maximum of 48. Only if a legal alternative gives the modeled opponent the same view and menu as the original may it receive credit for converting that same v7 reply into a king loss. Query actual v7 on that defender path; abstain on refusals. Use a common shadow seed scheme and fixed 180s hypothetical bank. Multiply capture difference by the remaining utility upside from the native cached value and deduct the larger of native solver cost, native leaf cost and zero. Reject moves that increase root immediate loss mass or reduce native immediate win mass; also reject new immediate king exposure relative to a nonterminal native successor on any checked private path. Choose the maximum positive net gain with deterministic tie break. Forced starts and emergencies are ineligible. Seal the first changed move and query receipts for each game before reading future labels. No further intervention on that origin.',
        evaluation='Independently replay both sides on the frozen-source Mac v7 worker to the sealed prefix under the same seeds. Require reproducible ordinary choice and full fixed-work prefix receipt including roots, strategy and iterations; charge archived post-decision bank equally. Play both branches to terminal at four fixed refinement rounds. Audit both replay files and forbid forfeits or incomplete trajectories. Unchanged origins contribute zero only to paired differences. Record conditional points, every win/draw/loss, improvements and regressions, paired 95% interval over color-paired opening families. These are off-clock mechanism tests. A time-charged Linux comparison is separate.',
        gate='All 24 starts accounted for and no operational failures. At least 4 changed origins and all-start gain of at least 5 percentage points with lower paired 95% bound above zero qualifies for a separately frozen timed test. No reroll or performance claim from activation. Stop on source, legality, receipt, clock or worker errors.',
        resources='Mac under local compute slot, sequential origins. No changes to release. No target-reply model training.')
    files=[plan_file,closed,HERE/'register_forks.py',HERE/'fork_check.py',HERE/'selector.py',
           HERE/'forecast.py',HERE/'study.py',ROOT/p['reader'],ROOT/p['brain'],ROOT/p['engine'],
           ROOT/'benchmarks/greek_gift_model/expert_choice_study.py',ROOT/'benchmarks/v7_alias_attack/local_check.py',
           ROOT/'vendor/mit-starter/referee.py']
    files+=list((ROOT/p['model']).glob('*.npz'))+[ROOT/r['source'] for r in test]
    p['pins']={str(f.relative_to(ROOT)):digest(f) for f in files}
    with (ROOT/'benchmarks/plans'/(ID+'.json')).open('x') as f:
        json.dump(p,f,indent=2);f.write('\n')


if __name__=='__main__':
    register()
