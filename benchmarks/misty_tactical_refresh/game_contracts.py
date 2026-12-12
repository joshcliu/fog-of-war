"""Check game-audit coverage using completed private-controller diagnostics."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tactical_refresh.game_match import audit_refresh


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--integration', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args(); accepted = []; rejected = 0
    for i in range(4):
        for arm in ('b', 'ab'):
            report = json.loads((a.integration/f'controller-{i}-{arm}/result.json').read_text())
            row = report['decision']; audit_refresh(row, growth=arm == 'ab')
            accepted.append((arm, row))
    # Every completed transaction's endpoint/root/depth/publication boundary
    # matters: corrupt actual reports instead of merely mirroring implementation.
    for arm, original in accepted:
        q = original['tacticalRefresh']
        if not q['committed'] or not q.get('refreshedPolicyPublished'): continue
        mutations = [lambda r: r['tacticalRefresh'].update(endpoint=r['endpoint']+2),
            lambda r: r['tacticalRefresh'].update(digest='wrong-private-history'),
            lambda r: r['tacticalRefresh'].update(rootCount=33),
            lambda r: r['tacticalRefresh'].update(updatedLeaves=1),
            lambda r: r['tacticalRefresh'].update(resolvedIterations=0),
            lambda r: r['tacticalRefresh'].update(refreshedPolicyPublished=False),
            lambda r: r['tacticalRefresh'].update(seconds=99.),
            lambda r: r.update(source='emergency')]
        for mutate in mutations:
            bad = deepcopy(original); mutate(bad)
            try: audit_refresh(bad, growth=arm == 'ab')
            except (AssertionError, KeyError, ValueError, TypeError): rejected += 1
            else: raise AssertionError('Corrupted transaction accepted')
        for index, query in enumerate(q['queries']):
            if query.get('source') == 'exact king-capture override': continue
            bad = deepcopy(original); bad['tacticalRefresh']['queries'][index]['depth'] = 1
            try: audit_refresh(bad, growth=arm == 'ab')
            except AssertionError: rejected += 1
            else: raise AssertionError('Incomplete depth accepted')
            break
    assert len(accepted) == 8 and rejected >= 18
    with a.output.open('x') as f:
        json.dump(dict(passed=True, acceptedRows=8, rejectedCorruptions=rejected,
            engineWork=False, newGames=0, strengthEvidence=False), f, indent=2); f.write('\n')


if __name__ == '__main__': main()
