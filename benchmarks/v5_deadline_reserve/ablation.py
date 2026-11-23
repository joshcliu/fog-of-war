"""Isolate dormant boards while both players retain the proved reply supervisor."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import shutil
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import referee
from benchmarks.obscuro_retention.study import actor
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.contracts import run as interrupt_contract
from benchmarks.v5_deadline_reserve.study import read, write_gz

SIDES = ('white', 'black')
ROLES = ('deadline', 'reserve', 'frozen')


def command(plan, role, seed, log, rounds=0):
    if role == 'frozen':
        cmd = actor(plan, 'baseline', seed)
        if rounds:
            cmd.extend(['--rounds', str(rounds)])
    else:
        binary = ROOT / (plan['reserveBrain'] if role == 'reserve' else plan['output'] + '/brain')
        cmd = [sys.executable, '-Bu', str(Path(__file__).with_name('player.py')),
               '--brain', str(binary), '--engine', str(ROOT / plan['stockfish']),
               '--role', 'candidate', '--seed', str(seed), '--rounds', str(rounds)]
    return cmd + ['--metrics', str(log)]


def qualify(plan, out):
    parent = (ROOT / plan['reserveBrain']).parent
    manifest = read(parent / 'build.json')
    assert manifest['binary'] == shared.sha(parent / 'brain')
    sources = out / 'sources'
    sources.mkdir()
    for name, digest in manifest['sources'].items():
        original = parent / 'sources' / name
        assert shared.sha(original) == digest
        shutil.copyfile(original, sources / name)
    brain = sources / 'brain.cpp'
    source = brain.read_text()
    original = 'if(bot->spare)bot->belief.spare_limit=opt.overflow_sample;'
    assert source.count(original) == 1
    brain.write_text(source.replace(original, 'if(bot->spare)bot->belief.spare_limit=0;'))
    subprocess.run(['g++', '-O3', '-std=c++17', '-pthread', brain, '-o', out/'brain'], check=True)
    parity = {}
    for role in ROLES:
        log = out / (role + '.jsonl')
        game = referee.run_match(command(plan, role, plan['safetySeed'], log, rounds=4),
                                 [sys.executable, str(ROOT/'vendor/mit-starter/baseline.py'), '--seed', '483'],
                                 max_plies=10)
        assert not game.get('failedSide')
        rows = list(map(json.loads, log.read_text().splitlines()))
        parity[role] = [{k:r[k] for k in ('move','positions','rootWorlds','strategy','iterations','expansions')}
                        for r in rows]
    assert len(parity['frozen']) >= 3 and parity['frozen'] == parity['reserve'] == parity['deadline']
    shared.save(out/'build.json', dict(parity=parity['deadline'], deadline=shared.sha(out/'brain'),
                candidateSource=shared.sha(brain), reserve=manifest['binary'],
                interrupted=interrupt_contract(out/'brain', ROOT / plan['stockfish'])))


def play(plan, dest):
    out = ROOT / plan['output']
    spec = read(dest/'spec.json')
    seat = SIDES.index(spec['color'])
    roles = [spec['opponent'], spec['opponent']]
    roles[seat] = 'deadline'
    commands = [command(plan, role, spec['seed'] + (i != seat)*1000000, dest/(SIDES[i]+'.jsonl'))
                for i,role in enumerate(roles)]
    shared.save(dest/'receipt.json', dict(roles=roles, commands=commands, clock=[180,2]))
    events = []
    wrapped = shared.limited_bot(shared.isolated_bot(referee.Bot, events), out/'slots', 6, dest/'startup.jsonl')
    limit = 12 if spec['stage'] == 'safety' else 10000
    with patch.object(referee, 'Bot', wrapped):
        game = referee.run_match(*commands, match_id=spec['id'], white_name=roles[0],
                                 black_name=roles[1], max_plies=limit)
    write_gz(dest/'replay.json.gz', game)
    write_gz(dest/'isolation.json.gz', events)
    assert 'startup' not in game['reason'].lower()
    audit_frames(game, limit)
    traces = {}
    for i, role in enumerate(roles):
        path = dest/(SIDES[i]+'.jsonl')
        rows = list(map(json.loads, path.read_text().splitlines())) if path.exists() else []
        actual = [r['move'] for r in game['frames'][1+i::2]]
        moves = [r['move'] for r in rows]
        failed = game.get('failedSide') == SIDES[i]
        assert len(actual)-1 <= len(moves) <= len(actual) + int(failed)
        common = min(len(actual), len(moves))
        assert moves[:common] == actual[:common]
        reserve = max((r.get('reserveBoards',0) for r in rows), default=0)
        restores = max((r.get('reserveSuccesses',0) for r in rows), default=0)
        if role == 'deadline':
            assert reserve == 0 and restores == 0
        traces[role] = dict(moves=len(actual), logged=len(rows), reserve=reserve, restores=restores,
                            policies=dict(Counter(r.get('decisionSource','native') for r in rows)))
        if path.exists():
            shared.compress(path)
    result = game['result']
    points = .5 if result=='1/2-1/2' else float((result=='1-0') == (seat==0))
    shared.save(dest/'score.json', dict(**spec, ok=True, result=result, points=points, traces=traces,
                                       failedSide=game.get('failedSide'), reason=game['reason']))


def run(plan_path):
    plan = read(plan_path)
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path, out/'protocol.json')
    for name,digest in (plan['hashes'] | plan['remoteHashes']).items():
        assert shared.sha(ROOT/name) == digest, name
    qualify(plan,out)
    allocation = shared.hardware(plan['resources'],plan['resources']['maximumWorkers'])
    shared.bounded.LANES = allocation['lanes']
    shared.save(out/'allocation.json',allocation)
    slots=out/'slots'
    slots.mkdir()
    for i in range(6):
        (slots/str(i)).touch()
    for stage in ('safety','match'):
        first, count = (plan['safetySeed'],1) if stage=='safety' else (plan['firstSeed'],25)
        specs = [dict(stage=stage,id=f'{op}-{seed}-{color}',opponent=op,seed=seed,color=color)
                 for op in ('reserve','frozen') for seed in range(first,first+count) for color in SIDES]
        random.Random(first).shuffle(specs)
        def one(spec,lane):
            dest=out/stage/spec['id']
            dest.mkdir(parents=True,exist_ok=False)
            shared.save(dest/'spec.json',spec)
            result=shared.bounded.run_logged([sys.executable,'-Bu',__file__,plan_path,'--game',dest],
                                             dest/'worker',lane,timeout=1800)
            if result['returncode']:
                raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1200:])
            return read(dest/'score.json')
        def publish(row):
            with (out/'completed.jsonl').open('a') as f:
                print(json.dumps(row),file=f)
            print(stage,row.get('id',row.get('spec')),row.get('points'),row.get('error',''),flush=True)
        rows=shared.schedule(specs,allocation['lanes'],one,publish)
        assert len(rows)==len(specs) and all(r['ok'] for r in rows)
        if stage=='safety':
            assert all(r['failedSide'] is None for r in rows)
    summary = {}
    for opponent in ('reserve','frozen'):
        panel=[r for r in rows if r['opponent']==opponent]
        assert len({(r['seed'],r['color']) for r in panel})==50
        summary[opponent]=dict(**shared.stats(panel),wdl=[sum(r['points']==v for r in panel) for v in (1,.5,0)],
                               ownForfeits=sum(r['failedSide']==r['color'] for r in panel))
    shared.save(out/'summary.json',summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('--game',type=Path)
    args=parser.parse_args()
    if args.game:
        play(read(args.plan),args.game)
    else:
        run(args.plan.resolve())
