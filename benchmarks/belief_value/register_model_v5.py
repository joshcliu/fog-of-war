"""Freeze the qualified-interpreter repair without changing sealed examples."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_value.data import read, save, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--qualification-plan', type=Path, required=True)
    args = parser.parse_args()
    qualification = read(args.qualification_plan)
    assert qualification['id'] == 'sketch5-learning-launcher-qualification-2026-11-12-v4'
    output = ROOT / qualification['output']
    terminal, result = read(output / 'terminal.json'), read(output / 'result.json')
    assert not terminal['failed'] and terminal['provenancePassed'] and result['passed']
    assert result['fitsStarted'] == result['predictionsMade'] == 0
    assert len(result['interpreters']) == 1
    interpreter = result['interpreters'][0]
    assert interpreter['actualWorkerCliPassed'] and interpreter['forcedNamespaceCollision']
    assert interpreter['processTree']['passed']
    assert interpreter['executable'].endswith('/.venv-attacker-v1/bin/python')
    actual = {name: sha(ROOT / name) for name in qualification['hashes']}
    assert actual == qualification['hashes'] == read(output / 'inputs-before.json')
    assert actual == read(output / 'inputs-after.json')

    original = ROOT / 'benchmarks/plans/sketch5-belief-value-model-2026-11-12-v3.json'
    plan = read(original)
    failure = ROOT / 'results/belief-value-model-dispatch-2026-11-12-v3-failure.json'
    failed = read(failure)
    assert failed['jobAbsent'] and failed['fitsStarted'] == failed['predictionsMade'] == 0
    inventory = read(ROOT / plan['inventory'])
    assert inventory['complete'] and len(inventory['games']) == 479
    assert inventory['grouping']['groups'] == dict(train=140, validation=31, test=29)
    assert all(sha(ROOT / name) == value for name, value in inventory['files'].items())
    # Reuse the sealed inventory byte for byte. No model consumed these holdouts.
    identity = 'sketch5-belief-value-model-2026-11-12-v5'
    target = ROOT / 'benchmarks/plans' / (identity + '.json')
    assert not target.exists() and not (ROOT / 'results' / identity).exists()
    names = set(plan['hashes'])
    names.update(qualification['hashes'])
    names.update(str(p.relative_to(ROOT)) for p in (
        original, failure, args.qualification_plan.resolve(),
        ROOT / 'benchmarks/belief_value/register_model_v5.py'))
    names.update(str(p.relative_to(ROOT)) for p in output.rglob('*') if p.is_file())
    plan.update(id=identity, registeredAt=datetime.now(timezone.utc).isoformat(),
                runner='benchmarks/belief_value/model_study_v2.py', output='results/' + identity,
                protocol='docs/belief-value-model-protocol-2026-11-12-v5.md',
                dispatch='scripts/remote_learning_v3.py',
                launcherQualification=qualification['id'],
                supersedesUnstartedModel=read(original)['id'],
                seeds=[94410001, 94410002], bootstrapSeed=94420001, contractSeed=94430001,
                hashes={name: sha(ROOT / name) for name in sorted(names)})
    assert sha(ROOT / plan['environmentFile']) == plan['remoteHashes'][plan['environmentFile']]
    save(target, plan)
    print(target)


if __name__ == '__main__':
    main()
