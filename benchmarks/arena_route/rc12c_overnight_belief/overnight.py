"""Run a fixed four-arm factorial on existing isolated Sketch5 match infrastructure."""
from collections import deque
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

from diagnostics import summarize_game
from score import grade, test_grade

HERE = Path(__file__).resolve().parent
RUNS = HERE.parent
ROOT = RUNS.parent
P = json.loads((HERE / 'protocol.json').read_text())
for name, digest in P['dependencySHA256'].items():
    if hashlib.sha256((RUNS / name).read_bytes()).hexdigest() != digest:
        raise RuntimeError(f'Changed match dependency {name}')
prior = RUNS / 'rc13-clock-validation-20261130-v1'
sys.path.insert(0, str(prior))
import run as host
sys.path.insert(0, str(prior / 'capacity'))
from capacity import available

BASE = ROOT / 'release' / P['base']
original_schedule = host.schedule


def schedule(specs):
    order = list(original_schedule(specs))
    rng = random.Random(next(iter(specs.values()))['firstSeed'])
    shuffled = deque()
    for i in range(0, len(order), len(P['arms'])):
        group = order[i:i+len(P['arms'])]
        if len({(op, pair, c) for op, arm, pair, c in group}) != 1:
            raise ValueError('Mixed seats in scheduling block')
        rng.shuffle(group)
        shuffled.extend(group)
    return shuffled


def validate(stage, item, specs, lane):
    op, arm, pair, color = item
    directory = HERE / stage / op
    stem = f'{arm}-{pair:03}-{color}'
    row = json.loads((directory/'games'/(stem+'.row.json')).read_text())
    replay = directory/'games'/(stem+'.json.gz')
    game = json.loads(gzip.decompress(replay.read_bytes()))
    other = 'black' if color == 'white' else 'white'
    seed, opponent_seed = host.seeds(specs[op], pair, color)
    expected = (arm, pair, color, seed, opponent_seed, ','.join(map(str, lane)))
    if tuple(row[k] for k in ('arm','pair','color','candidateSeed','opponentSeed','cpus')) != expected:
        raise ValueError(('Slot identity', item))
    if row['infra'] or row['failedSide'] is not None or game.get('failedSide') is not None:
        raise ValueError(('Counted failure', item, row))
    points = {'1-0':float(color=='white'),'0-1':float(color=='black'),'1/2-1/2':.5}[game['result']]
    clock = {'baseSeconds':180, 'incrementSeconds':2} if stage=='field' else {'baseSeconds':45,'incrementSeconds':1}
    if (game[color], game[other], game['result'], game['reason'], points, game['timeControl']) != (
            arm, op, row['result'], row['reason'], row['points'], clock) or row['reason'] not in host.ENDINGS:
        raise ValueError(('Referee identity', item))
    for side, pkg, sd, overrides in ((color,BASE,seed,P['arms'][arm]), (other,ROOT/'release'/op,opponent_seed,{})):
        head = json.loads(game['privateDiagnostics'][side].splitlines()[0])
        if (head['checkpoint'], head['seed'],head['settings']) != ('fogitos-'+pkg.name,sd, host.defaults(pkg)|overrides):
            raise ValueError(('Unverified strength settings', item, side))
    digest = host.turn_costs(directory,row)[1] if stage=='field' else host.digest(replay)
    diag = summarize_game(game, color, directory/'metrics'/(stem+'.candidate.jsonl'))
    return dict(**row, panel=op, replaySHA256=digest, diagnostics=diag)


def main():
    with (HERE/'started.json').open('x') as f:
        json.dump({'pid':os.getpid(),'time':time.time()}, f)
    if HERE.name != P['id'] or any(k.startswith('FOW_') for k in os.environ):
        raise RuntimeError('Unexpected run location or player override')
    host.write(HERE/'progress.json', dict(stage='preflight'))
    subprocess.run(['sha256sum','--quiet','-c','sources.sha256'],cwd=HERE,check=True)
    host.HERE, host.PLAN, host.PACKAGE = HERE, P, BASE
    host.acquire, host.validate, host.schedule = available, validate, schedule
    host.seeds = lambda spec, pair, color: (spec['firstSeed']+pair,spec['firstSeed']+pair+P['opponentSeedOffset'])
    host.check_seeds()
    test_grade()
    for pkg, digest in {P['base']:P['candidateSHA256'], **P['opponentHashes']}.items():
        host.verify(ROOT/'release'/pkg,digest)
    defaults = host.defaults(BASE)
    if (defaults['FOW_WEIGHT_ROOTS'],defaults['FOW_WEIGHT_TOP'],defaults['FOW_ENGINE_TERMS']) != (
            '128','96','2.816,-7.948,0.032,0.358'):
        raise ValueError('Unexpected base settings')
    for name,digest in host.HARNESS.items():
        if host.digest(ROOT/'src'/name)!=digest: raise ValueError(('Harness hash',name))
    for opponent in P['panels']:
        dst = HERE/'runners'/opponent
        dst.mkdir(parents=True)
        src = (ROOT/'src/runner.py').read_text()
        if src.count("else 'v7'")!=2: raise ValueError('Runner identity')
        (dst/'runner.py').write_text(src.replace("else 'v7'",'else '+repr(opponent)))
        shutil.copy2(ROOT/'src/referee.py',dst/'referee.py')
    host.write(HERE/'preflight.json',dict(seedBlocksVerified=True,packagesVerified=True,
               normal=len(schedule(P['panels'])),safety=len(schedule(P['safety'])),arms=P['arms']))
    leases = []
    try:
        safety = host.play('safety',P['safety'],leases)
        host.write(HERE/'safety.json',{a:host.tally([r for r in safety if r['arm']==a]) for a in P['arms']})
        rows = host.play('field',P['panels'],leases)
    finally:
        for _, handles in leases:
            for handle in handles: handle.close()
    result = grade(rows,P['panels'])
    host.write(HERE/'decision.json',result)
    host.write(HERE/'progress.json',dict(stage='complete',games=len(rows),selected=result['selected']))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        host.write(HERE/'error.json',dict(error=repr(exc)))
        raise

