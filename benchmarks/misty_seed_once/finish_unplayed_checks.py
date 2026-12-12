"""Read-only contracts for the proposed amendment; never starts a game."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from benchmarks.misty_reachability.local import locked_job, save


def read(path):
    return json.loads(Path(path).read_text())


def checks(plan):
    from benchmarks.misty_seed_once.finish_unplayed import remaining
    proposal = read(ROOT/plan['proposal'])
    source = read(ROOT/proposal['originalProtocol'])
    progress = read(ROOT/source['output']/'progress.json')
    expected = remaining(source, progress)
    assert [tuple(r[k] for k in ('arm', 'phase', 'seed', 'color')) for r in proposal['games']] == expected
    rejected = []
    for kind in ('failed-play', 'duplicate', 'missing', 'pending', 'active', 'selected', 'error', 'new-seed'):
        p = deepcopy(progress); s = deepcopy(source)
        if kind == 'failed-play': p['attempts'][-1]['returncode'] = 1
        elif kind == 'duplicate': p['attempts'][-1] = p['attempts'][-2]
        elif kind == 'missing': p['attempts'].pop()
        elif kind == 'pending': p['pending'] = 'combined-screen-2406111-white'
        elif kind == 'active': p['active'] = p['pending']
        elif kind == 'selected': p['selected'] = 'combined'
        elif kind == 'error': p['error'] = 'forfeit'
        elif kind == 'new-seed': s['arms']['combined']['screenSeed'] += 1
        try:
            remaining(s, p)
        except (AssertionError, KeyError, ValueError):
            rejected.append(kind)
        else:
            raise AssertionError('Accepted corrupted continuation scope: '+kind)
    assert proposal['resources'] == source['resources'] and proposal['hostAdmission'] == source['hostAdmission']
    assert proposal['clock'] == source['screen']
    assert all(not (ROOT/source['output']/f'{a}-{p}-{s}-{c}').exists() for a, p, s, c in expected)
    return dict(passed=True, exactUnplayedGames=expected, preservedClosedGames=58,
                rejectedCorruptions=rejected, unchangedResourcesAndClocks=True,
                approvalGranted=False, newGames=0, dispatched=False)


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--child', action='store_true'); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = read(a.plan)
    if a.child:
        save(a.output/'audit.json', checks(plan)); return
    with locked_job(a.plan) as job:
        job.run('review', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                          '--child', '--output', job.out/'review'], 60)


if __name__ == '__main__':
    main()
