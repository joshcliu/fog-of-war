"""Run two source-equivalent macOS smoke games, recorded separately from the Linux cohort."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from benchmarks.compute_slot import compute_slot
from benchmarks.v6_belief_parallel.playing import audit_replay
from benchmarks.v5_deadline_reserve.study import write_gz
from benchmarks.v8_sighting_preparation.package import ROOT, NAME, PARENT, sha

sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def smoke(out):
    if sys.platform != 'darwin':
        raise RuntimeError('This diagnostic is for macOS only')
    out.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        scratch=Path(tmp)
        archives={'combined':ROOT/'dist/research'/NAME,'v7':ROOT/'dist/fogitos-v7-tactical32.zip'}
        assert sha(archives['v7'].read_bytes())==PARENT
        digests={k:sha(v.read_bytes()) for k,v in archives.items()}
        for name,archive in archives.items():
            d=scratch/name
            with ZipFile(archive) as z:
                z.extractall(d)
            subprocess.run(['c++','-O3','-std=c++17','-pthread',d/'native/brain.cpp','-o',d/'bin/brain'],check=True)
            (d/'bin/brain').chmod(0o755)
            # Both extracted copies get the same host-only replacement. Linux tests use verbatim archives.
            (d/'thp_policy.py').write_text(
                "def configure(*, allow_unsupported):\n"
                "    assert allow_unsupported\n"
                "    return {'supported': False, 'host': 'darwin'}\n")
            shutil.copy2(ROOT/'results/arena-openings-v1/reference/assets/stockfish14',d/'bin/stockfish14')
        results=[]
        for slot,order in enumerate([('combined','v7'),('v7','combined')]):
            prefix=('white','black')[slot]
            commands=[['env','PATH='+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],
                       'bash',str(scratch/name/'run.sh'),'--seed',str(432550001+i),
                       '--metrics',str(out/(prefix+'-'+name+'.jsonl'))] for i,name in enumerate(order)]
            game=referee.run_match(*commands,base=180,increment=2,match_id='local-smoke-'+prefix,
                                   white_name=order[0],black_name=order[1])
            write_gz(out/(prefix+'-replay.json.gz'),game)
            audit_replay(game,[180,2])
            if game.get('failedSide'):
                raise RuntimeError('Smoke game failure: '+game['reason'])
            trace=list(map(json.loads,(out/(prefix+'-combined.jsonl')).read_text().splitlines()))
            played=game['frames'][slot+1::2]
            assert len(played)-1<=len(trace)<=len(played) and all(t['move']==f['move'] for t,f in zip(trace,played))
            turns=[t for t in trace if t['decisionSource']=='search']
            assert turns and all(t['tacticalEnabled'] and t['combinedBelief'] and t['nightMode']=='prepare'
                                 and t['move']==t['nativeMove'] and 'sightCalls' in t for t in turns)
            row=dict(color=prefix,result=game['result'],plies=len(game['frames'])-1,reason=game['reason'],
                     searches=len(turns),sightDirected=sum(t['sightDirected'] for t in turns),
                     reused=sum(t.get('preparedRootsReused',0) for t in turns))
            results.append(row)
            print(row,flush=True)
        report=dict(platform=sys.platform,role='Local source mechanics only',archives=digests,games=results)
        (out/'result.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    with compute_slot('Local v8 RC1 source smoke'):
        smoke(ROOT/'results/local-v8-sighting-preparation-smoke-2026-11-24-v2')
