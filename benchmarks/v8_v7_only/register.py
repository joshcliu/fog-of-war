"""Amend only future opponents, resource placement and the corresponding qualification gates."""
from pathlib import Path
import json
from benchmarks.v8_parallel_qualification import register as old
from benchmarks.v7_defender_memory import register as defense

ROOT = old.ROOT
HERE = Path(__file__).resolve().parent
JOB = 'sketch5-v8-v7-only-2026-11-24-v1'
AFTER = 'sketch5-v7-overnight-field-2026-11-24-v5'
PLANS = old.TARGET.parent
TARGET = PLANS / (JOB + '.json')
PARENTS = dict(old.STUDIES, defender=defense.PLAN)
CHECKPOINT = 'c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258'
QUALIFICATION = ('Use submitted v7 in every opponent seat at 180+2. '
                 'After candidate selection require 120/200 points on the sealed direct block, '
                 'a paired 95% lower bound above 50% and zero forfeits. '
                 'Apply the same gate on a separate set of 200 v7 games for replication.')


def save(path, plan):
    if path.exists():
        if json.loads(path.read_bytes()) != plan:
            raise ValueError('Existing registration differs: ' + str(path))
        return
    with path.open('x') as f:
        json.dump(plan, f, indent=2)
        f.write('\n')


def register():
    pins = {}
    remote_pins = {}
    children = {}
    for arm, path in PARENTS.items():
        p = json.loads(path.read_bytes())
        key = 'sketch5-v7-only-' + arm + '-2026-11-24-v1'
        original = str(path.relative_to(ROOT))
        if p['release'] != CHECKPOINT:
            raise ValueError('Expected the submitted v7 baseline')
        p.update(id=key, output='results/'+key, runner='benchmarks/v8_v7_only/'+arm+'.py',
                 originalProtocol=original, opponents=['v7'], after=AFTER)
        p['resources'] = dict(p['resources'], maximumWorkers=64, placementSampleSeconds=3)
        if arm == 'defender':
            p['design'] = p['design'].split(' Matched field of')[0] + ' Twenty opening/seed pairs in both seats against v7 only.'
            p['interpretation'] = ('Conditional screen for independent study. Compare with ordinary and the v7 self-play control '
                                   'on the same v7 fixtures. Require positive lower paired bounds against both, '
                                   'positive gain against the v7 control and zero candidate forfeits.')
            p['operations'] = 'Run in the joint v7-only allocation. Preserve per-lane readiness, clocks, and the private diagnostic.'
        else:
            del p['panels']['transfer']
            if not all(stage['opponents']==['v7'] for stage in p['panels'].values()):
                raise ValueError(original)
            p.pop('transfer', None)
            for name in ('qualification','selection'):
                if name in p:
                    p[name] = QUALIFICATION if name=='qualification' else p[name].split('A locked')[0]
            p['v7OnlyQualification'] = QUALIFICATION
            if arm in ('clocks','policies'):
                p['selection'] = ('Require 44/80 or better and two points above the matched control with zero forfeits '
                                  'before locking one candidate. Use the existing priority order on ties.')
        sources = [path, HERE/(arm+'.py'), HERE/'register.py', ROOT / json.loads(path.read_bytes())['runner']]
        for f in sources:
            p['hashes'][str(f.relative_to(ROOT))] = old.first.digest(f)
        dest = PLANS/(key+'.json')
        save(dest,p)
        children[arm] = str(dest.relative_to(ROOT))
        for target, mapping in ((pins,p['hashes']),(remote_pins,p['remoteHashes'])):
            for name, digest in mapping.items():
                if target.setdefault(name,digest) != digest:
                    raise ValueError('Conflicting source pin: ' + name)
        pins[children[arm]]=old.first.digest(dest)
    for f in (HERE/'study.py', ROOT/'benchmarks/v8_parallel_qualification/study.py'):
        pins[str(f.relative_to(ROOT))]=old.first.digest(f)
    save(TARGET,dict(id=JOB,runner='benchmarks/v8_v7_only/study.py',output='results/'+JOB,after=AFTER,
                     studies=children,hashes=pins,remoteHashes=remote_pins,release=CHECKPOINT,
                     resources=p['resources'],opponents=['v7'],qualification=QUALIFICATION,
                     allocation='Select disjoint four-thread lanes by observed available CPU time and topology. '
                     'Preserve 48 GiB host reserve and 12 GiB per lane, up to 64 games across four panels. '
                     'Share one startup permit and retain readiness checks.'))


if __name__ == '__main__':
    register()
