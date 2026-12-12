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
    parser.add_argument('--environment-plan', type=Path, required=True)
    parser.add_argument('--gpu-plan', type=Path, required=True)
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

    environment = read(args.environment_plan)
    assert environment['id'] == 'sketch5-learning-environment-preflight-2026-11-12-v1'
    environment_output = ROOT / environment['output']
    environment_result = read(environment_output / 'result.json')
    assert environment_result['passed'] and environment_result['packageInventoryMatched']
    assert not read(environment_output / 'terminal.json')['failed']
    environment_pins = dict(environment['hashes']); environment_pins.update(environment['remoteHashes'])
    assert environment_pins == read(environment_output / 'inputs-before.json') == read(environment_output / 'inputs-after.json')
    assert environment_pins == {n:sha(ROOT/n) for n in environment_pins}
    gpu = read(args.gpu_plan)
    assert gpu['id'] == 'sketch5-learning-gpu-qualification-2026-11-12-v1'
    gpu_output = ROOT / gpu['output']
    gpu_terminal = read(gpu_output / 'terminal.json'); gpu_result = read(gpu_output / 'probe.json')
    assert not gpu_terminal['failed'] and gpu_terminal['provenancePassed'] and gpu_result['passed']
    assert gpu_result['fitsStarted'] == 0 and not gpu_result['labelsRead']
    assert len(gpu_result['arms']) == 4 and all(r['finiteGpuGradients'] and r['equivalentCpuOutputsAndGradients'] for r in gpu_result['arms'])
    assert gpu['hashes'] == read(gpu_output/'inputs-before.json') == read(gpu_output/'inputs-after.json')
    assert gpu['hashes'] == {n:sha(ROOT/n)for n in gpu['hashes']}
    original = ROOT / 'benchmarks/plans/sketch5-belief-value-model-2026-11-12-v5.json'
    plan = read(original)
    failed_output = ROOT / plan['output']
    failed_terminal = read(failed_output / 'terminal.json')
    assert failed_terminal['failed'] and failed_terminal['provenancePassed'] and not failed_terminal['modelTrained']
    assert not (failed_output/'data').exists() and not (failed_output/'training-executions.json').exists()
    assert all(v['passed'] for v in read(failed_output/'contracts.json').values())
    failure = ROOT / 'results/belief-value-model-dispatch-2026-11-12-v3-failure.json'
    failed = read(failure)
    assert failed['jobAbsent'] and failed['fitsStarted'] == failed['predictionsMade'] == 0
    inventory = read(ROOT / plan['inventory'])
    assert inventory['complete'] and len(inventory['games']) == 479
    assert inventory['grouping']['groups'] == dict(train=140, validation=31, test=29)
    assert all(sha(ROOT / name) == value for name, value in inventory['files'].items())
    # Reuse the sealed inventory byte for byte. No model consumed these holdouts.
    identity = 'sketch5-belief-value-model-2026-11-12-v7'
    target = ROOT / 'benchmarks/plans' / (identity + '.json')
    assert not target.exists() and not (ROOT / 'results' / identity).exists()
    names = set(plan['hashes'])
    names.update(qualification['hashes'])
    names.update(environment['hashes'])
    names.update(gpu['hashes'])
    names.update(str(p.relative_to(ROOT)) for p in (
        original, failure, args.qualification_plan.resolve(),
        ROOT / 'benchmarks/belief_value/register_model_v7.py', args.environment_plan.resolve(), args.gpu_plan.resolve()))
    names.update(str(p.relative_to(ROOT)) for p in output.rglob('*') if p.is_file())
    names.update(str(p.relative_to(ROOT)) for p in environment_output.rglob('*') if p.is_file())
    names.update(str(p.relative_to(ROOT)) for p in failed_output.rglob('*') if p.is_file())
    names.update(str(p.relative_to(ROOT)) for p in gpu_output.rglob('*') if p.is_file())
    plan.update(id=identity, registeredAt=datetime.now(timezone.utc).isoformat(),
                runner='benchmarks/belief_value/model_study_v3.py', output='results/' + identity,
                protocol='docs/belief-value-model-protocol-2026-11-12-v7.md',
                dispatch='scripts/remote_learning_v5.py', environmentQualification=environment['id'], gpuQualification=gpu['id'],
                launcherQualification=qualification['id'],
                supersedesUnstartedModel=read(original)['id'],
                seeds=[94610001, 94610002], bootstrapSeed=94620001, contractSeed=94630001,
                hashes={name: sha(ROOT / name) for name in sorted(names)})
    assert sha(ROOT / plan['environmentFile']) == plan['remoteHashes'][plan['environmentFile']]
    save(target, plan)
    print(target)


if __name__ == '__main__':
    main()
