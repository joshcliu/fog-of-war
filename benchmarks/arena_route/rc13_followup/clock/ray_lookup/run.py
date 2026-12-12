"""Exactness and paired Sketch5 cost of the RC13 ray lookup."""
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/'lane_tools'))
from field import ARENA, LEASES, PY, verify, write
from trap_study import acquire, reserved
from install import install

PLAN = json.loads((HERE/'protocol.json').read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def grade(records):
    pairs = {}
    expensive = 0
    for record in records:
        baseline, lookup = record['observationSeconds']
        group = pairs.setdefault(record['pair'], [0., 0.])
        group[0] += baseline
        group[1] += lookup
        expensive += record['expensiveUpdates']
    if len(records) != 12 or len(pairs) != 6:
        raise ValueError('Missing replay pair')
    def saving(groups):
        return 1 - sum(r[1] for r in groups) / sum(r[0] for r in groups)
    groups = list(pairs.values())
    rng = random.Random(278943)
    samples = sorted(saving(rng.choices(groups, k=len(groups))) for _ in range(10000))
    interval = [samples[249], samples[9749]]
    observed = saving(groups)
    return dict(histories=len(records), expensiveUpdates=expensive, fractionSaved=observed,
                paired95=interval, observationSeconds=[sum(x[i] for x in groups) for i in (0,1)],
                advance=expensive >= 20 and observed >= .10 and interval[0] > 0.)


def main():
    with (HERE/'started.json').open('x') as f:
        json.dump(dict(pid=os.getpid(), at=time.time()), f)
    if any(k.startswith('FOW_') for k in os.environ):
        raise ValueError('Unexpected launcher override')
    for name, expected in json.loads((HERE/'inputs.json').read_text()).items():
        if digest(HERE/name) != expected:
            raise ValueError(name)
    LEASES.mkdir(exist_ok=True)
    slots = []
    while not slots:
        write(HERE/'progress.json', dict(stage='waiting for a leased lane', histories=0))
        slots = acquire(1, [])
        if not slots:
            time.sleep(45)
    lane, handles = slots[0]
    parent = ARENA/'release'/PLAN['parent']
    verify(parent, PLAN['packageSha256'])
    candidate = HERE/'candidate'
    shutil.copytree(parent, candidate)
    install(candidate/'native')
    def command(args, name, *, stdin=None, single=False):
        with (HERE/name).open('x') as log:
            while set(lane) & reserved():
                time.sleep(30)
            cpus = str(lane[0]) if single else ','.join(map(str,lane))
            subprocess.run(['taskset','-c',cpus,'prlimit','--as=8589934592','--',*map(str,args)],
                           stdin=stdin, stdout=log, stderr=subprocess.STDOUT, cwd=HERE,
                           pass_fds=tuple(h.fileno() for h in handles), check=True, timeout=2400)
    write(HERE/'progress.json', dict(stage='compile and verify', lane=lane, histories=0))
    cc = ['c++','-O3','-std=c++17','-pthread']
    flag = '-DFOW_RC13_LOOKUP_RAYS=1'
    for label, path in (('stock',parent), ('lookup',candidate)):
        opts = [flag] if label == 'lookup' else []
        command([*cc,*opts,'-I',path/'native',HERE/'replay.cpp','-o',HERE/label], f'build-{label}.log')
    command([*cc,flag,'-I',candidate/'native',HERE/'verify.cpp','-o',HERE/'exact'], 'build-exact.log')
    command([HERE/'exact'], 'exact.log', single=True)
    command([*cc,flag,candidate/'native/brain.cpp','-o',candidate/'bin/brain'], 'build-brain.log')
    for label, path in (('stock',parent), ('lookup',candidate)):
        command([PY,'-B',HERE/'parity.py',path,HERE/'cases'],f'parity-{label}.log')
    parity = [json.loads((HERE/f'parity-{s}.log').read_text().splitlines()[-1]) for s in ('stock','lookup')]
    if parity[0] != parity[1]:
        raise ValueError('Fixed-work searches differ')
    write(HERE/'verification.json', dict(exhaustive=(HERE/'exact.log').read_text().strip(),
                                         search=parity[0], candidateBrain=digest(candidate/'bin/brain')))
    cases = sorted((HERE/'cases').glob('*.txt'))
    if len(cases) != 12:
        raise ValueError('Missing private transcripts')
    records = []
    for i, path in enumerate(cases):
        tag, index, color = path.stem.split('-')
        if tag != 'A3' or color not in ('white','black'):
            raise ValueError(path)
        order = ('stock','lookup') if (int(index)+(color=='white'))%2 == 0 else ('lookup','stock')
        write(HERE/'progress.json', dict(stage='paired private replay', lane=lane, histories=i, active=path.stem))
        for s in order:
            with path.open() as events:
                command([HERE/s,parent/'model/policy.bin',parent/'model/book.bin',color],
                        path.stem+'-'+s+'.log', stdin=events, single=True)
        logs = [[row.split() for row in (HERE/(path.stem+'-'+s+'.log')).read_text().splitlines()] for s in ('stock','lookup')]
        if len(logs[0]) != len(path.read_text().splitlines()) or [r[:-1] for r in logs[0]] != [r[:-1] for r in logs[1]]:
            raise ValueError(('Weighted replay diverged', path.stem))
        seconds = [[float(row[-1]) for row in rows if row[1]=='O'] for rows in logs]
        record = dict(pair=int(index),color=color,order=order,events=len(logs[0]),
                      observationSeconds=[sum(a) for a in seconds],expensiveUpdates=sum(t>.1 for t in seconds[0]),
                      peakBoards=max(int(r[2]) for r in logs[0]))
        records.append(record)
        with (HERE/'closed.jsonl').open('a') as f:
            print(json.dumps(record), file=f)
    result = grade(records)
    write(HERE/'decision.json', result)
    write(HERE/'progress.json', dict(stage='complete', histories=12, advance=result['advance']))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        write(HERE/'error.json', dict(error=repr(e)))
        raise
