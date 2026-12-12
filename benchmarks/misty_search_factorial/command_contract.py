"""Remote regression: disabled execution delegates byte-for-byte to B."""
import argparse
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_search_factorial.commands import ARMS, FLAGS, command
from benchmarks.misty_search_factorial import soft_only


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--parent', type=Path, required=True)
    p.add_argument('--refinement', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    parent = json.loads(a.parent.read_text())
    refinement = json.loads(a.refinement.read_text())
    rows = {arm: command(parent, refinement, arm, 1600001, '/tmp/factorial-contract.jsonl')
            for arm in ARMS}
    for arm, row in rows.items():
        assert ('--tree-refinement' in row) == ('R' in arm)
        assert ('--soft-neighborhood' in row) == ('S' in arm)
        assert ('--source' in row) == ('R' in arm)
        assert all(flag in row for flag in FLAGS)
        assert row[0] == parent['python'] == refinement['python']
    disabled = command(parent, refinement, 'B', 1600001, '/tmp/factorial-contract.jsonl',
                       disabled_wrapper=True)

    class Delegated(Exception):
        pass

    with patch.object(sys, 'argv', disabled[1:]), patch.object(soft_only.os, 'execv', side_effect=Delegated) as execute:
        try:
            soft_only.main()
        except Delegated:
            pass
        else:
            raise AssertionError('Disabled wrapper did not exec')
    execute.assert_called_once_with(parent['python'], rows['B'])
    rejected = 0
    for bad in (['--soft-neighborhood'], ['--soft-neighborhood', *FLAGS, '--tree-refinement'],
                ['--soft-neighborhood', *FLAGS, '--source', refinement['source']]):
        with patch.object(sys, 'argv', ['soft_only.py', *bad]):
            try:
                soft_only.main()
            except ValueError:
                rejected += 1
            else:
                raise AssertionError('Invalid soft-only configuration accepted')
    (a.output / 'report.json').write_text(json.dumps(dict(
        passed=True, disabledExecMatched=True, rejectedConfigurations=rejected,
        commands=rows, engineWork=False), indent=2) + '\n')


if __name__ == '__main__':
    main()
