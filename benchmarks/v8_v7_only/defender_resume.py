"""Resume the unopened v7-only defender matches using the qualified Linux build."""
from pathlib import Path
from shutil import copy2
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v8_v7_only import defender

worker = defender.worker
field = worker.field
grid = worker.grid
previous = 'sketch5-v7-only-defender-2026-11-24-v1'
job = 'sketch5-v7-only-defender-resume-2026-11-24-v1'
prior = ROOT / 'results' / previous
plans = ROOT / 'benchmarks/plans'
artifacts = ('protocol.json', 'build.json', 'brain', 'private-diagnostics.json')


def check_prior():
    if any((prior / name).exists() for name in ('match', 'match-roster.json', 'match-closed.jsonl', 'result.json')):
        raise RuntimeError('Previous study has match activity or a final result')
    diag = field.read(prior / 'private-diagnostics.json')
    if diag['memoryPassed'] or not diag['depthPassed']:
        raise ValueError('Unexpected defender diagnostic')
    receipt = field.read(prior / 'build.json')
    if grid.engine.digest(prior / 'brain') != receipt['brain']:
        raise ValueError('Original Linux build differs from its receipt')
    return receipt


def register_resume():
    from benchmarks.v8_v7_only import register

    check_prior()
    original = plans / (previous + '.json')
    p = field.read(original)
    if field.read(prior / 'protocol.json') != p:
        raise ValueError('Sketch5 ran a different protocol')
    runner = Path(__file__).resolve().relative_to(ROOT)
    p.update(id=job, after=register.JOB, output='results/' + job, runner=str(runner),
             operations='Resume after the joint job releases its locks. Reuse the measured Linux diagnostic and binary. '
                        'Use the one startup permit in preflight and matches. Play the original unplayed fixtures once.')
    p['resources']['maximumWorkers'] = 10
    for f in (ROOT / runner, original):
        p['hashes'][str(f.relative_to(ROOT))] = grid.engine.digest(f)
    for name in artifacts:
        f = prior / name
        p['remoteHashes'][str(f.relative_to(ROOT))] = grid.engine.digest(f)
    register.save(plans / (job + '.json'), p)


def qualified_build(plan, out):
    receipt = check_prior()
    for name in ('brain', 'private-diagnostics.json'):
        dst = out / name
        copy2(prior / name, dst)
        if grid.engine.digest(dst) != plan['remoteHashes'][str((prior / name).relative_to(ROOT))]:
            raise ValueError('Recovered artifact differs: ' + name)
    field.save(out / 'reused-from.json', dict(study=previous, files=list(artifacts)))
    return receipt


def single_slot(limited):
    def make(parent, directory, count, log, timeout=300.):
        return limited(parent, directory, 1, log, timeout)
    return make


def run(path):
    plan = field.read(path)
    if (plan['id'] != job or plan['opponents'] != ['v7']
            or plan['release'] != field.read(prior / 'protocol.json')['release']):
        raise ValueError('Unexpected defender recovery protocol')
    with field.bank.compute_slot(job), patch.object(field.bank.shared, 'limited_bot', single_slot(field.bank.shared.limited_bot)), patch.multiple(
            grid, build=qualified_build, roster=worker.roster, summarize=defender.summarize, __file__=worker.__file__):
        grid.run(plan, path)


if __name__ == '__main__':
    if sys.argv[1:] == ['--register']:
        register_resume()
    else:
        run(Path(sys.argv[1]).resolve())
