"""Validate strict game audits with explicitly projected historical fixtures."""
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
    a = p.parse_args(); accepted = []; rejected = 0; projections = []
    for i in range(4):
        for arm in ('b', 'ab'):
            report = json.loads((a.integration/f'controller-{i}-{arm}/result.json').read_text())
            original = report['decision']; q = original['tacticalRefresh']
            snapshot = report['before']['snapshot']
            assert report['rerootedDiagnostic'] and original['snapshot'] == snapshot
            assert q['endpoint'] == original['endpoint'] == snapshot['endpoint'] == 0
            assert q['digest'] == original['digest'] == snapshot['digest']
            assert original['ply'] > 0
            # These reports label a historical game ply but were explicitly
            # re-rooted at a new private sample. They are not live-game rows.
            # Require the unchanged live-game audit to reject that mismatch.
            try: audit_refresh(original, growth=arm == 'ab')
            except AssertionError: pass
            else: raise AssertionError('Live-game endpoint gate unexpectedly relaxed')
            row = deepcopy(original)
            row['ply'] = snapshot['endpoint']
            audit_refresh(row, growth=arm == 'ab')
            projections.append(dict(case=i, arm=arm, historicalPly=original['ply'],
                projectedEndpoint=row['ply'], changedFields=['ply'],
                originalRejectedByStrictGameAudit=True))
            accepted.append((arm, row))
    # Every completed transaction's endpoint/root/depth/publication boundary
    # matters: corrupt actual reports instead of merely mirroring implementation.
    for arm, original in accepted:
        q = original['tacticalRefresh']
        if not q['committed'] or not q.get('refreshedPolicyPublished'): continue
        mutations = [lambda r: r.update(ply=r['endpoint']+2),
            lambda r: r['tacticalRefresh'].update(endpoint=r['endpoint']+2),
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
            engineWork=False, newGames=0, strengthEvidence=False,
            fixtureProjectionOnly=True, projections=projections,
            liveGameEndpointGateUnchanged=True), f, indent=2); f.write('\n')


if __name__ == '__main__': main()
