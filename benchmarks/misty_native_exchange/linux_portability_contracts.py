"""Local admission tests for the future Linux diagnostic; no engine imports."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def contracts(out):
    from benchmarks.misty_native_exchange import linux_portability as target
    fixture = out/'fixture'
    fixture.mkdir()
    protocol = b'{"id":"test-only-mac-screen"}\n'
    (fixture/'protocol.json').write_bytes(protocol)
    score = dict(completedGames=24, expectedGames=24, partial=False,
                 cleanAudits=True, points=15., technicalFailures=0, forfeits=0,
                 wins=14, draws=2, losses=8)
    gate = dict(passed=True, summary=score,
                protocolSha256=hashlib.sha256(protocol).hexdigest())
    review = dict(passed=True, targetGatePassed=True,
        scores={k:score[k] for k in ('completedGames', 'points', 'wins', 'draws', 'losses')},
        games=[{} for _ in range(24)])
    plan = dict(status='registered', macScreenGate='gate.json',
        macScreenReview='review.json', macScreenProtocol='protocol.json',
        expectedFilesSha256={'gate.json':'fixture', 'review.json':'fixture'},
        prerequisites=['prerequisite.json'])

    def invoke(p, g, r, prerequisite=True):
        for name, value in [('gate',g), ('review',r), ('prerequisite',dict(passed=prerequisite))]:
            (fixture/(name+'.json')).write_text(json.dumps(value))
        with patch.object(target, 'ROOT', fixture):
            target.admission(p)

    invoke(plan, gate, review)
    rejected = []
    for kind in ('draft', 'failed-screen', 'failed-review', 'review-selection-failed',
                 'partial', 'missing-game', 'wrong-target-count', 'below-threshold',
                 'technical-failure', 'forfeit', 'dirty-audit', 'score-disagreement',
                 'missing-reviewed-game', 'changed-protocol', 'unpinned-terminal',
                 'failed-prerequisite'):
        p, g, r = copy.deepcopy((plan, gate, review))
        prereq = True
        if kind == 'draft': p['status'] = 'draft'
        elif kind == 'failed-screen': g['passed'] = False
        elif kind == 'failed-review': r['passed'] = False
        elif kind == 'review-selection-failed': r['targetGatePassed'] = False
        elif kind == 'partial': g['summary']['partial'] = True
        elif kind == 'missing-game': g['summary']['completedGames'] = 23
        elif kind == 'wrong-target-count': g['summary']['expectedGames'] = 25
        elif kind == 'below-threshold': g['summary']['points'] = 14.5
        elif kind == 'technical-failure': g['summary']['technicalFailures'] = 1
        elif kind == 'forfeit': g['summary']['forfeits'] = 1
        elif kind == 'dirty-audit': g['summary']['cleanAudits'] = False
        elif kind == 'score-disagreement': r['scores']['points'] = 16
        elif kind == 'missing-reviewed-game': r['games'].pop()
        elif kind == 'changed-protocol': g['protocolSha256'] = 'changed'
        elif kind == 'unpinned-terminal': del p['expectedFilesSha256']['review.json']
        elif kind == 'failed-prerequisite': prereq = False
        try:
            invoke(p, g, r, prereq)
        except (AssertionError, ValueError):
            rejected.append(kind)
        else:
            raise AssertionError('Accepted invalid admission: '+kind)
    return dict(passed=True, validCompleteScreenAccepted=True, rejected=rejected,
                checks=len(rejected)+1, engineProcesses=0, newGames=0,
                linuxValidated=False, strengthEvidence=False,
                limitations='Admission contracts only; compiler, inherited lock, Linux runtime, '
                            'native equivalence and game strength are not exercised.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--child-output', type=Path)
    args = parser.parse_args()
    from benchmarks.misty_reachability.local import locked_job, save
    if args.child_output:
        save(args.child_output/'result.json', contracts(args.child_output))
        return
    plan = json.loads(args.plan.read_text())
    with locked_job(args.plan) as job:
        folder = job.run('admission-contracts', [job.runtime['pythonPath'], __file__,
            '--plan', args.plan.resolve(), '--child-output', job.out/'admission-contracts'],
            plan['processSeconds'])
        save(job.out/'gate.json', json.loads((folder/'result.json').read_text()))


if __name__ == '__main__':
    main()
