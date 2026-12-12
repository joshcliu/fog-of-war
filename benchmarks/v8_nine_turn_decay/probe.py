"""Verify distinct-board coverage and schedule boundaries from private observations."""
import json
import math
import os
from pathlib import Path
import subprocess
import time

from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v8_opening_census import study as census
from benchmarks.v8_nine_turn_decay.build import HERE, ROOT

MODES = ('gradual64', 'step64', 'step256')


def flags(mode):
    return dict(FOGITOS_NINE_TURN_ROOTS=mode, FOGITOS_EXACT_BELIEF='1',
                FOGITOS_TARGET_256='1', FOGITOS_ADD_128='0', FOGITOS_FRESH_GROWTH='joint',
                FOGITOS_FRESH_DEPTH_AUDIT='1', FOGITOS_OPENING_CARRY='prepared')


def goal(mode, turn, anchor, available):
    if turn <= 9:
        return available
    if mode == 'step256':
        return min(available, 256)
    power = max(0, 30 - turn) / 21 if mode == 'gradual64' else 0
    return min(available, math.floor(64 * (max(64, anchor) / 64) ** power + .5))


def verify(row, mode, turn):
    target = goal(mode, turn, row['scheduleAnchor'], row['positions'])
    before = row['scheduleCoveredBefore']
    assert row['seq'] == turn and row['rootTarget'] == target
    assert row['openingActive'] == (turn <= 9) and row['censusTarget'] == row['positions']
    assert row['requestedFresh'] == max(0, target-before)
    assert row['censusCovered'] == before + row['freshWorlds'] <= row['positions']
    assert row['censusComplete'] == (row['censusCovered'] == row['positions'])
    assert row['rootWorlds'] == row['carriedWorlds'] - row['offPathWorlds'] + row['freshWorlds']
    assert before <= row['distinctCarried'] <= row['carriedWorlds']-row['offPathWorlds']
    if not row['censusMemoryStop']:
        assert row['censusCovered'] == max(target,before)
    assert row['scheduleAnchorTurn'] <= min(9,turn)
    if turn <= 9:
        assert row['scheduleAnchor'] == row['positions'] and row['scheduleAnchorTurn'] == turn


def preflight(plan,dest,spec):
    parity = census.native_probe(plan,dest,spec)
    side = 'white' if spec['white'] else 'black'
    case = next(r for r in json.loads((HERE/'private.json').read_bytes()) if r['side']==side)
    out = ROOT/plan['output']
    checks = {}
    for mode,turn in [('gradual64',9),('gradual64',16),('step64',16),('step256',16),('gradual64',30)]:
        env=os.environ | flags(mode) | dict(FOW_TACTICAL32='tactical',
            FOW_PRIOR_MODEL=str(ROOT/plan['frozenExperiment']/'model'),
            FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
            FOW_PRIOR_PYTHON=str(ROOT/plan['modelPython']),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
        end=time.monotonic()+178
        data=b''.join(wire(n,'-', '-' if n==turn else v['forced'],180,end,v['views'])
                      for n,v in enumerate(case['turns'][:turn],1))
        run=subprocess.run([out/'brain','candidate',side[0],str(plan['probeSeed']),ROOT/plan['stockfish'],'0'],
                           env=env,input=data,capture_output=True,timeout=185,check=True)
        ready,*lines=run.stdout.splitlines()
        assert ready==b'READY' and len(lines)==turn
        rows=list(map(json.loads,lines))
        assert all(r['choice']==recorded['forced'] for r,recorded in zip(rows[:-1],case['turns']))
        r=rows[-1]
        verify(r,mode,turn)
        assert r['choice'] in r['strategy'] and r['iterations']>0 and not r['censusMemoryStop']
        assert r['scheduleAnchorTurn']==9 and r['scheduleAnchor']==rows[8]['positions']>256
        assert r['positions']>256 and (turn!=30 or r['rootTarget']==64)
        checks[f'{mode}-{turn}']={k:r[k] for k in ('positions','rootTarget','scheduleAnchor','scheduleCoveredBefore','censusCovered','freshWorlds','carriedWorlds','choice')}
    assert 64 < checks['gradual64-16']['rootTarget'] < checks['gradual64-9']['rootTarget']
    return dict(defaultParity=parity,case=case['game'],checks=checks)
