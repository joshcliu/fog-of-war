"""Synthetic isolation tests; no public outcome labels or fitting."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.freeze import group_records, split_records


def run():
    beginning = datetime(2026, 11, 1, tzinfo=timezone.utc)
    def row(identity, minutes, teams=(('a', 1), ('b', 1)), moves=None):
        return dict(id=identity, createdAt=(beginning + timedelta(minutes=minutes)).isoformat(),
                    teams=teams, moves=moves or [identity + str(i) for i in range(30)])
    rows = [row('old_train', 0), row('paired', 10, (('b', 1), ('a', 1))), row('bridge', 40),
            row('new_version', 10, (('a', 2), ('b', 1))), row('separate', 71),
            row('old_test', 200), row('test_relative', 220), row('fresh', 400)]
    opening = row('same_opening', 1000, (('x', 1), ('y', 1)), rows[0]['moves'][:24] + ['z'] * 7)
    rows.append(opening)
    exact = row('exact', 2000, (('d', 2), ('e', 3)), rows[-2]['moves'])
    rows.append(exact)
    groups = group_records(rows)
    assert groups['old_train'] == groups['paired'] == groups['bridge'] == groups['same_opening']
    assert groups['separate'] != groups['old_train']
    assert groups['new_version'] != groups['paired']
    assert groups['old_test'] == groups['test_relative']
    assert groups['fresh'] == groups['exact']
    old = {'old_train': 'train', 'old_test': 'test'}
    assignments = split_records(rows, old, 101140000)
    split = {r['id']: r['split'] for r in assignments}
    assert split['old_train'] == 'train' and split['old_test'] == 'excluded_prior_holdout'
    for name in ('paired', 'bridge', 'same_opening', 'test_relative'):
        assert split[name] == 'excluded_prior_family'
    assert split['fresh'] == split['exact'] and split['fresh'] in ('validation', 'test')
    altered = deepcopy(rows)
    for r in altered:
        r.update(result='opposite', score=100000, board='hidden', rating=-1, reason='forfeit')
    assert split_records(altered, old, 101140000) == assignments
    assert split_records(list(reversed(rows)), old, 101140000) == assignments
    try:
        group_records(rows + [rows[0]])
    except ValueError:
        pass
    else:
        raise AssertionError('Duplicate ID accepted')
    return dict(passed=True, checks=['temporal_transitivity', 'color_pairing', 'version_separation',
                'timestamp_boundary', 'opening_duplicate', 'full_duplicate', 'old_train_preserved',
                'old_holdout_excluded', 'old_family_excluded', 'new_family_kept_together',
                'outcome_independent', 'order_independent', 'duplicate_id_rejected'], assignments=assignments)


if __name__ == '__main__':
    plan_path = Path(sys.argv[1])
    plan = json.loads(plan_path.read_text())
    folder = ROOT / plan['output']
    folder.mkdir(parents=True, exist_ok=False)
    try:
        with compute_slot(plan['id']):
            for name, digest in plan['hashes'].items():
                assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
            result = run()
            (folder / 'review.json').write_text(json.dumps(result, indent=2) + '\n')
    except BaseException as exc:
        (folder / 'failure.json').write_text(json.dumps(dict(error=repr(exc)), indent=2) + '\n')
        raise
