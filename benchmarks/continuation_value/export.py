"""Export reached-root labels from audited continuations, never referee features.

This development-only dataset is too small for training/validation claims.
"""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read(p): return json.loads(p.read_text())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--review', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); plan = read(a.plan); review = read(a.review)
    assert review['passed'] and len(review['groups']) == len(plan['cases'])
    root = ROOT/plan['output']; records = []; pins = {str(a.plan):sha(a.plan), str(a.review):sha(a.review)}
    for i, case in enumerate(plan['cases']):
        features_by_action = {}
        for j, seed in enumerate(case['rolloutSeeds']):
            for k, action in enumerate(case['actions']):
                folder = root/f'rollout-{i}-{j}-{k}'
                # Feature extraction reads only this player's sealed messages.
                path = folder/case['side']/'private-rpc.jsonl'
                messages = [json.loads(s) for s in path.read_text().splitlines()]
                restore = messages[2]['value']; state = messages[3]['value']
                assert restore['op'] == 'restore' and state['complete']
                features = dict(side=case['side'], observations=restore['observations'],
                    ownMoves=restore['ownMoves'], legalActions=state['legal'], action=action,
                    originalActionValues=case['actionValues'])
                assert action in features['legalActions']
                if action in features_by_action: assert features_by_action[action] == features
                features_by_action[action] = features
                # Outcomes are labels/provenance, never part of features.
                result = read(folder/'result.json'); assert result['passed']
                target = None if result['censored'] else (0.5 if result['result']=='1/2-1/2' else
                    float((result['result']=='1-0') == (case['side']=='white')))
                records.append(dict(group=case['family'], parent=case['id'], continuationSeed=seed,
                    features=features, label=dict(points=target, censored=result['censored'], reason=result['reason']),
                    provenance=dict(policy=plan['payload'], originalValuesAreNotProbabilities=True,
                                    refereeFeatures=False, developmentOnly=True)))
                pins[str(path.relative_to(ROOT))] = sha(path)
                pins[str((folder/'result.json').relative_to(ROOT))] = sha(folder/'result.json')
    assert len(records) == 4*len(plan['cases'])
    result = dict(records=records, hashes=pins, groups=sorted({r['group'] for r in records}),
                  trainingAuthorizedByThisExport=False, warning='Four development families, no held-out accuracy or strength claim')
    with a.output.open('x') as f: json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(records=len(records),groups=len(result['groups']),output=str(a.output))))


if __name__ == '__main__': main()
