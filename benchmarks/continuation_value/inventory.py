"""Conservative archival inventory; does not run engines or select on score."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    'sketch5-discovery-fullgame-2026-11-12-v1':
        ('results/discovery-fullgame-review-2026-11-12-v1.json', 'discovery'),
    'sketch5-continual-fullgame-2026-11-11-v3':
        ('results/continual-fullgame-review-2026-11-11-v3.json', 'continual'),
}


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def digest(value): return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def inventory():
    games = []; exclusions = []; pins = {}; parents = {}; prefixes = {}; moves_seen = {}
    def find(x):
        parents.setdefault(x, x)
        if parents[x] != x: parents[x] = find(parents[x])
        return parents[x]
    def join(a, b):
        a, b = sorted((find(a), find(b))); parents[b] = a
    for study, (review_path, policy) in SOURCES.items():
        review = read(ROOT/review_path); assert review['artifactAuditPassed']
        pins[review_path] = sha(ROOT/review_path)
        plan_path = 'benchmarks/plans/'+study+'.json'; plan = read(ROOT/plan_path)
        pins[plan_path] = sha(ROOT/plan_path)
        for audited in review['games']:
            if audited['stage'] != 'screen': continue
            folder = ROOT/'results'/study/audited['id']/'game'
            spec = read(folder/'spec.json'); replay = read(folder/'replay.json')
            assert sha(folder/'replay.json') == audited['replaySha256']
            family = study+':'+str(spec['seed']); find(family)
            files = {name: str((folder/name).relative_to(ROOT)) for name in
                     ('replay.json', 'spec.json', 'commands.json', 'summary.json', 'candidate-metrics.jsonl')}
            for path in files.values(): pins[path] = sha(ROOT/path)
            failure = audited.get('failure') or audited.get('auditFailure')
            if failure or not audited['workerAuditPassed'] or replay['result'] not in ('1-0','0-1','1/2-1/2'):
                exclusions.append(dict(id=audited['id'], study=study, family=family,
                                       reason='no clean terminal strategic label', failure=failure))
                continue
            assert replay['timeControl'] == dict(baseSeconds=180.0, incrementSeconds=2.0)
            trajectory = [f['move'] for f in replay['frames'][1:]]
            exact = digest(trajectory)
            if exact in moves_seen:
                join(family, moves_seen[exact]['family'])
                exclusions.append(dict(id=audited['id'], study=study, family=family,
                    reason='duplicate complete trajectory', duplicateOf=moves_seen[exact]['id']))
                continue
            item = dict(id=study+'/'+audited['id'], family=family, seed=spec['seed'],
                side='white' if spec['white'] else 'black', ownPolicy=policy,
                opponentPolicy=spec['opponent'], files=files, trajectoryHash=exact,
                plies=len(trajectory), timeControl=replay['timeControl'])
            moves_seen[exact] = item
            # Same first 24 accepted moves imply shared reached histories; keep
            # those games together even when original seeds/cohorts differ.
            if len(trajectory) >= 24:
                prefix = digest(trajectory[:24])
                if prefix in prefixes: join(family, prefixes[prefix])
                else: prefixes[prefix] = family
            games.append(item)
    # Previously examined pilot families are always development/training only.
    pilot = 'results/sketch5-discovery-fullgame-2026-11-12-v1/'
    forced = {find(g['family']) for g in games if g['files']['replay.json'].startswith(pilot)
              and 'screen-fogitos-v5-0' in g['files']['replay.json']
              and int(g['id'].split('-')[-2]) <= 4}
    groups = sorted({find(g['family']) for g in games})
    order = sorted(set(groups)-forced, key=lambda x:digest(['value-split-v1', x]))
    assert len(order) >= 24
    tests = set(order[:12]); validation = set(order[12:20])
    for g in games:
        g['group'] = find(g['family'])
        g['split'] = 'test' if g['group'] in tests else 'validation' if g['group'] in validation else 'train'
        g['developmentEligible'] = True
    return dict(games=games, exclusions=exclusions, hashes=pins,
        sourceStudies=list(SOURCES), groups=len(groups), forcedTrainingGroups=sorted(forced),
        splitGroups=dict(Counter(next(g['split'] for g in games if g['group']==k) for k in groups)),
        splitGames=dict(Counter(g['split'] for g in games)),
        duplicatePolicy='Complete trajectories deduplicated; both colors/seeds and common24ply prefixes unioned',
        eligibility='Only explicitly listed completed Linux development screens; no confirmation, replication, arena or Mac games',
        limitations='Historical development holdout, not fresh tournament validation. Prior outcomes were publicly inspected, never used for splitting.',
        trainingAuthorizedByInventory=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=inventory()
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('games','exclusions','hashes')}))
    print(json.dumps(dict(games=len(result['games']),exclusions=result['exclusions'],pins=len(result['hashes']))))


if __name__=='__main__':main()
