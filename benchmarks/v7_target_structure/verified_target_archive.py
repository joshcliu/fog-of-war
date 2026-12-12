"""Identify both seats of timed v7 controls by their recorded commands."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import shutil

from benchmarks.v7_target_structure import twin_histories as archive


ROOT = archive.ROOT
FROZEN = 'results/sketch5-v6-tactical-sampler-games-2026-11-21-v1'
REMOTE = '/mnt/md0/jcliu/fog-of-war/'
MATCHES = ('v7-pressure-gate-2026-11-22-v1', 'v7-obscuro-response-field-2026-11-23-v1',
           'v7-hidden-reply-field-2026-11-23-v1', 'v7-hidden-mobility-2026-11-22-v2')
CONFIRM = 'v7-overnight-field-2026-11-24-v5'


def expected_command(spec_path, spec, side):
    metrics = (spec_path.parent / (side+'.jsonl')).relative_to(ROOT)
    return ['env', 'FOW_STREAMED_SEARCH=0', 'OMP_NUM_THREADS=1', 'OPENBLAS_NUM_THREADS=1',
            'MKL_NUM_THREADS=1', 'FOW_TACTICAL32=tactical', 'FOW_PRIOR_MODEL='+REMOTE+FROZEN+'/model',
            'FOW_PRIOR_PYTHON='+REMOTE+'.venv-attacker-v1/bin/python',
            'FOW_PRIOR_SCRIPT='+REMOTE+'benchmarks/v6_tactical_sampler/server.py',
            REMOTE+'.build/misty-system-allocator-v1/venv/bin/python', '-Bu',
            REMOTE+'benchmarks/v5_deadline_reserve/player.py', '--brain', REMOTE+FROZEN+'/brain',
            '--engine', REMOTE+'results/sketch5-2026-10-25/incumbent/reference/assets/stockfish14',
            '--role', 'candidate', '--seed', str(spec[side+'Seed']), '--rounds', '0',
            '--metrics', REMOTE+str(metrics), '--laboratory']


def verify(spec_path):
    spec = json.loads(spec_path.read_bytes())
    assert spec['arm']=='ordinary' and spec['opponent']==spec.get('mode','v7')=='v7'
    assert spec.get('variant','ordinary')=='ordinary' and spec_path.parent.name==spec['id']
    receipt = json.loads(spec_path.with_name('receipt.json').read_bytes())
    assert receipt['commands']==[expected_command(spec_path,spec,side) for side in ('white','black')]
    assert receipt['opening']==spec['opening'] and receipt['clock']==[180,2]
    return spec


def sources():
    release = archive.digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    groups = defaultdict(list)
    pins = {}
    for name in (*MATCHES,CONFIRM):
        study = ROOT/'results'/('sketch5-'+name)
        path = study/'protocol.json'
        protocol=json.loads(path.read_bytes())
        assert protocol['release']==release and protocol['frozenExperiment']==FROZEN and protocol['clock']==[180,2]
        pins[str(path.relative_to(ROOT))]=archive.digest(path)
        pattern='confirm/v7-*-v7-*/spec.json' if name==CONFIRM else 'match/v7-*-ordinary-*/spec.json'
        for spec_path in sorted(study.glob(pattern)):
            if not spec_path.with_name('replay.json.gz').is_file():
                continue
            spec=verify(spec_path)
            groups[tuple(spec['opening'][:2])].append(str(spec_path.relative_to(ROOT)))
    return groups,pins


def pin_inputs(pins, inputs):
    for rel in inputs:
        spec=ROOT/rel
        for f in (spec, spec.with_name('receipt.json'), spec.with_name('replay.json.gz')):
            pins[str(f.relative_to(ROOT))]=archive.digest(f)


def materialize(spec_paths, destination):
    """Change only the two display labels in an independent derived copy."""
    destination.mkdir()
    result={}
    for rel in sorted(set(spec_paths)):
        path=ROOT/rel
        spec=verify(path)
        source=path.with_name('replay.json.gz')
        with gzip.open(source,'rt') as handle:
            replay=json.load(handle)
        assert all(replay[s]==('ordinary' if s==spec['color'] else 'v7') for s in ('white','black'))
        assert replay['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
        assert [f['move'] for f in replay['frames'][1:1+len(spec['opening'])]]==spec['opening']
        folder=destination/spec['id']
        folder.mkdir()
        target=folder/source.name
        with gzip.open(target,'xt',compresslevel=1) as handle:
            json.dump(replay | {'white':'v7','black':'v7'},handle)
        with gzip.open(target,'rt') as handle:
            normalized=json.load(handle)
        assert normalized | {s:replay[s] for s in ('white','black')} == replay
        shutil.copyfile(path,folder/path.name)
        result[rel]=dict(spec=str((folder/path.name).relative_to(ROOT)),input=archive.digest(source),
                         commands=archive.digest(path.with_name('receipt.json')),derived=archive.digest(target))
    archive.write(destination/'manifest.json',result)
    return result
