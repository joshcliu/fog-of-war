"""Admission/accounting controls for the newly prepared strength runner."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_threat_strata.screen_study import screen_gate


def main():
    output = Path(sys.argv[1])
    assert not output.exists()
    plan = json.loads((ROOT / 'benchmarks/plans/local-misty-threat-strata-screen-2026-11-11-v1.json').read_text())
    specs = plan['games']
    assert len({g['seed'] for g in specs}) == 12
    assert all({g['color'] for g in specs if g['seed'] == seed} == {'white', 'black'}
               for seed in {g['seed'] for g in specs})
    assert all(g['base'] == 180 and g['increment'] == 2 for g in specs)
    results = [dict(seed=s['seed'], color=s['color'], result='1-0' if s['color'] == 'white' else '0-1',
                    score=1., failure=None) for s in specs]
    audits = [dict(passed=True) for _ in specs]
    checks = []
    def check(name, condition):
        assert condition, name
        checks.append(name)
    check('complete winner advances', screen_gate(specs, results, audits)['passed'])
    check('23 wins cannot advance', not screen_gate(specs, results[:-1], audits[:-1])['passed'])
    check('empty cannot advance', not screen_gate(specs, [], [])['passed'])
    fifteen = deepcopy(results)
    for row in fifteen[15:]:
        row.update(score=0., result='0-1' if row['color'] == 'white' else '1-0')
    check('15 points advances', screen_gate(specs, fifteen, audits)['passed'])
    lower = deepcopy(fifteen); lower[14].update(score=.5, result='1/2-1/2')
    check('14.5 points fails', not screen_gate(specs, lower, audits)['passed'])
    forfeits = deepcopy(results); forfeits[0]['failure'] = 'black'
    check('opponent forfeit disqualifies', not screen_gate(specs, forfeits, audits)['passed'])
    missing = deepcopy(results); missing[0].update(result='*', score=None)
    check('unknown result disqualifies', not screen_gate(specs, missing, audits)['passed'])
    failed = deepcopy(audits); failed[0]['passed'] = False
    check('failed audit disqualifies', not screen_gate(specs, results, failed)['passed'])
    check('missing audit disqualifies', not screen_gate(specs, results, audits[:-1])['passed'])
    for name, rows in [('duplicate game', [results[0], *results]),
                       ('unregistered seed', [dict(results[0], seed=-1), *results[1:]]),
                       ('wrong color scoring', [dict(results[0], score=0.), *results[1:]])]:
        try:
            screen_gate(specs, rows, audits)
        except AssertionError:
            checks.append(name + ' rejected')
        else:
            raise AssertionError(name)
    paths = ['benchmarks/misty_threat_strata/screen_study.py', 'benchmarks/misty_threat_strata/game_review.py',
             'benchmarks/misty_threat_strata/screen_contracts.py']
    hashes = {}
    for name in paths:
        raw = (ROOT / name).read_bytes()
        ast.parse(raw)
        hashes[name] = hashlib.sha256(raw).hexdigest()
    result = dict(passed=True, checks=checks, hashes=hashes, newGames=0,
                  scope='Schedule/result/selection controls and Python parsing only; real wire safety is a separate prerequisite.')
    output.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
