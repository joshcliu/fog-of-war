"""Resume the original fixtures on fewer lanes that pass a pinned Stockfish preflight."""
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v7_overnight_field import resume_readiness as first

field, digest, previous = first.field, first.digest, first.previous
PARENT = first.NEW
JOB = 'sketch5-v7-overnight-field-2026-11-24-v5'
FAILED = 'v6-4261800003-prepare-white'
PLAN = ROOT/'benchmarks/plans'/(JOB+'.json')


def reviewed_rows(plan):
    saved = first.reviewed_rows(plan)
    out = ROOT/'results'/PARENT
    expected = {s['id']:s for s in field.read(out/'screen-roster.json')}
    failure, = field.read(out/'result.json')['errors']
    assert failure['spec'] == expected[FAILED] and 'Pre-game Stockfish readiness failed' in failure['error']
    assert field.read(out/'result.json')['completed'] == 767
    bad = out/'screen'/FAILED
    assert field.read(bad/'spec.json') == expected[FAILED]
    checks = field.read(bad/'readiness.json')
    assert len(checks) == plan['readinessAttempts'] and all(c['handshake'] and c['seconds'] > 1.5 for c in checks)
    assert not any((bad/n).exists() for n in ('receipt.json','startup.jsonl','audited.json','replay.json.gz'))
    archived = set()
    new = set()
    errors = []
    for line in (out/'screen-closed.jsonl').read_text().splitlines():
        entry = json.loads(line)
        if not entry['ok']:
            errors.append(entry)
            continue
        row = entry['row']
        name = row['id']
        assert name not in archived and all(row[k] == v for k,v in expected[name].items())
        archived.add(name)
        key = ('screen',name)
        if key in saved:
            assert entry == saved[key]
            continue
        d = out/'screen'/name
        assert 'source' not in entry and field.read(d/'spec.json') == expected[name]
        assert field.read(d/'audited.json') == row and (d/'replay.json.gz').is_file() and (d/'receipt.json').is_file()
        saved[key] = dict(ok=True,row=row,source=str(d.relative_to(ROOT)))
        new.add(name)
    assert errors == [failure] and len(archived) == 767 and len(new) == 48
    assert archived == {name for stage,name in saved if stage == 'screen'}
    for artifact in ('audited.json','receipt.json','replay.json.gz','spec.json'):
        assert {f.parent.name for f in (out/'screen').glob('*/'+artifact)} == (new | {FAILED} if artifact=='spec.json' else new)
    assert not (out/'locked.json').exists()
    return saved


def register():
    original = PLAN.with_name(PARENT+'.json')
    p = field.read(original)
    p.update(id=JOB,output='results/'+JOB,runner=str(Path(__file__).resolve().relative_to(ROOT)),
             resources=dict(p['resources'],maximumWorkers=14),
             laneAmendment='Retain all 767 screened games. All eight Stockfish handshakes on lane 4 exceeded 1.5 s before either actor started. At most 14 separately pinned four-thread lanes. Each must pass two pre-game UCI probes at the original 1.5 s limit before admission. Keep the original per-fixture tests, bots, seeds, opening blocks, clocks, selection and confirmation. Play the 593 unstarted fixtures only. Record execution segment.')
    old = ROOT/'results'/PARENT
    for f in [old/n for n in ('protocol.json','result.json','screen-closed.jsonl','screen-roster.json','build.json','allocation.json')]+[old/'screen'/FAILED/'readiness.json']:
        p['remoteHashes'][str(f.relative_to(ROOT))] = digest(f)
    for f in [original,Path(__file__).resolve()]:
        p['hashes'][str(f.relative_to(ROOT))] = digest(f)
    reviewed_rows(p)
    if PLAN.exists():
        assert field.read(PLAN)==p
    else:
        with PLAN.open('x') as f:
            json.dump(p,f,indent=2)
            f.write('\n')


def run(plan,path):
    for name,h in (plan['hashes'] | plan['remoteHashes']).items():
        assert digest(ROOT/name)==h,name
    saved = reviewed_rows(plan)
    original_schedule = previous.schedule_v2
    original_hardware = field.bank.shared.hardware
    def schedule(specs,lanes,play,publish):
        inherited, pending = [], []
        for spec in specs:
            row = saved.get((spec['stage'],spec['id']))
            if row is None:
                pending.append(spec)
            else:
                assert all(row['row'][k]==v for k,v in spec.items())
                publish(row)
                inherited.append(row)
        return inherited+original_schedule(pending,lanes,play,publish)

    def hardware(resources,count):
        allocation = original_hardware(resources,count)
        def qualify(cpus):
            checks = []
            for _ in range(2):
                start = time.monotonic()
                try:
                    proc = subprocess.run(['taskset','-c',','.join(map(str,cpus)),str(ROOT/plan['stockfish'])],
                        input='uci\nisready\nquit\n',capture_output=True,text=True,timeout=5)
                    ok = proc.returncode == 0 and {'uciok','readyok'} <= set(proc.stdout.splitlines())
                except subprocess.TimeoutExpired:
                    ok = False
                checks.append(dict(seconds=time.monotonic()-start,handshake=ok))
            return dict(cpus=cpus,checks=checks,passed=all(c['handshake'] and c['seconds']<=1.5 for c in checks))
        with ThreadPoolExecutor(max_workers=len(allocation['lanes'])) as pool:
            evidence = list(pool.map(qualify,allocation['lanes']))
        field.save(ROOT/plan['output']/'lane-readiness.json',evidence)
        lanes = [row['cpus'] for row in evidence if row['passed']]
        if not lanes:
            raise RuntimeError('No lane passed pre-game readiness. No games admitted.')
        print(f'{len(lanes)} lanes passed. Retaining 767 screen games. 593 original fixtures to play.',flush=True)
        return dict(allocation,lanes=lanes,initialLanes=allocation['lanes'])

    limited = field.bank.shared.limited_bot
    with patch.object(previous,'schedule_v2',schedule),patch.object(field.bank.shared,'hardware',hardware),patch.object(
            field,'sha',digest),patch.object(previous.study,'command',previous.command),patch.object(
            field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        previous.execute(plan,path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan',nargs='?')
    parser.add_argument('--register',action='store_true')
    args=parser.parse_args()
    if args.register:
        register()
    else:
        path=Path(args.plan).resolve()
        plan=field.read(path)
        with field.bank.compute_slot(plan['id']):
            run(plan,path)
