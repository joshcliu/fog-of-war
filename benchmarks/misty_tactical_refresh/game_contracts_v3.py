"""Remote-only regression for real handled deadlines/book and strict rejection.

Reuses saved telemetry, not engine replay. Runs under the study's compute lock
before any fresh safety game; V2 transaction corruption contracts stay intact.
"""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tactical_refresh.decision_review import decision
from benchmarks.misty_tactical_refresh.game_contracts_v2 import main as transaction_contracts


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--integration', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    fixtures = json.loads(a.fixtures.read_text())
    assert fixtures['developmentOnly'] and not fixtures['engineReplay']
    cases = fixtures['cases']
    assert set(cases) == {'search:normal', 'emergency:normal', 'book:normal',
        'search_checkpoint:whole-turn commit deadline', 'emergency:whole-turn search deadline'}
    for case in cases.values():
        source = ROOT/case['sourceFile']
        assert hashlib.sha256(source.read_bytes()).hexdigest() == case['sourceSha256']
        original = [json.loads(line) for line in source.read_text().splitlines()
                    if json.loads(line)['ply'] == case['row']['ply']]
        assert original == [case['row']]
        decision(case['row'])
    rejected = 0

    def reject(row, mutation):
        nonlocal rejected
        bad = deepcopy(row); mutation(bad)
        try: decision(bad)
        except (AssertionError, KeyError, TypeError, ValueError): rejected += 1
        else: raise AssertionError('Invalid decision path accepted')

    common = [lambda r: r.update(source='unknown'),
        lambda r: r.update(endpoint=r['endpoint']+2),
        lambda r: r.update(digest='different-private-history'),
        lambda r: r.update(decisionSeconds=r['budgetSeconds']+1),
        lambda r: r.update(decisionSeconds=float('nan')),
        lambda r: r.update(error='unhandled engine crash'),
        lambda r: r['uci'].update(hardKills=1)]
    for case in cases.values():
        for mutation in common: reject(case['row'], mutation)
    retained = cases['search_checkpoint:whole-turn commit deadline']['row']
    for mutation in [lambda r: r.update(error=None),
        lambda r: r.update(searchInterrupted=False),
        lambda r: r.update(retainedCommitUsed=False),
        lambda r: r.update(completedPolicyRetained=False),
        lambda r: r['kingGuard'].update(completed=False),
        lambda r: r['kingGuard'].update(output='a1a1')]: reject(retained, mutation)
    book = cases['book:normal']['row']
    for mutation in [lambda r: r.update(policyAction='invented'),
        lambda r: r.update(iterations=1), lambda r: r.update(treeNodes=1),
        lambda r: r.update(error='whole-turn search deadline')]: reject(book, mutation)
    emergency = cases['emergency:whole-turn search deadline']['row']
    for mutation in [lambda r: r.update(searchInterrupted=False),
        lambda r: r.update(retainedCommitUsed=True)]: reject(emergency, mutation)
    assert rejected == 47
    transaction_path = a.output.with_name('transaction-fixtures.json')
    saved = sys.argv
    try:
        sys.argv = [saved[0], '--integration', str(a.integration), '--output', str(transaction_path)]
        transaction_contracts()
    finally: sys.argv = saved
    transaction = json.loads(transaction_path.read_text())
    assert transaction['passed'] and transaction['liveGameEndpointGateUnchanged']
    result = dict(transaction, decisionPathContractsPassed=True,
        acceptedDecisionCategories=list(cases), rejectedDecisionCorruptions=rejected,
        noBotOrClockChange=True, engineWork=False, newGames=0)
    with a.output.open('x') as stream: json.dump(result, stream, indent=2); stream.write('\n')


if __name__ == '__main__': main()
