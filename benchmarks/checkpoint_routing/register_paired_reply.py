"""Seal action-pair inputs, stripping referee boards and subsequent game results."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name('paired_reply_design.json')
RUNNER = 'benchmarks/checkpoint_routing/paired_reply_study.py'


def register():
    design = read(DESIGN)
    origins = read(ROOT/design['origins'])
    ref = read(ROOT/design['referenceStudy'])
    cohort = {**design,'python':ref['python'],'nativePython':ref['nativePython'],
              'output':'results/'+design['id'],'runner':RUNNER,'status':'registered',
              'resources':{'maximumWorkers':design['workers']},'inputs':[]}
    directory = ROOT/'results/local-paired-reply-inputs-2026-11-17-v1'
    directory.mkdir(exist_ok=False)
    assert len({c['originSeed'] for c in origins['cases'].values()})==len({c['opening'] for c in origins['cases'].values()})==32
    for key,case in origins['cases'].items():
        history = read(ROOT/origins['discovery']/case['id']/(case['side']+'-private.json'))
        assert len(history['observations'])==case['ply']+1 and case['native']==case['actions'][0]
        path=directory/f'{int(key):03d}.json'
        save(path,dict(index=int(key),actions=case['actions'],private=history))
        cohort['inputs'].append(str(path.relative_to(ROOT)))
    pins = {k:v for k,v in ref['hashes'].items() if k.startswith(('benchmarks/','scripts/','vendor/','research/'))}
    new_files = [DESIGN,Path(__file__),ROOT/RUNNER,Path(__file__).with_name('paired_reply.py'),
                 Path(__file__).with_name('score_paired_reply.py'),*(directory.glob('*.json'))]
    pins.update({str(f.relative_to(ROOT)):sha(f) for f in new_files})
    assert all(sha(ROOT/k)==v for k,v in pins.items())
    cohort['hashes']=pins
    cohort['remoteHashes']={k:v for k,v in ref['remoteHashes'].items() if k.startswith(design['parent']+'/')}
    assert any(k.endswith('runtime/stockfish') for k in cohort['remoteHashes'])
    save(ROOT/'benchmarks/plans'/(cohort['id']+'.json'),cohort)


if __name__=='__main__':
    with compute_slot('seal native paired-reply comparison'):
        register()
