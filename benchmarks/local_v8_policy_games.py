"""Four source-level playing checks on macOS while the separate Sketch5 cohort is queued."""
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile
from benchmarks.compute_slot import compute_slot
from benchmarks.v8_policy_alternatives import build
from benchmarks.v8_policy_alternatives.probe import flags
from benchmarks.v8_sighting_preparation.local_play import referee,audit_replay,write_gz,PARENT,sha


def run(out):
    if sys.platform!='darwin':raise ValueError('macOS source diagnostics only')
    out.mkdir(exist_ok=False)
    # Interleave candidate/control, with colors and player seeds fixed per seat.
    schedule=[('initial','white'),('filter','black'),('filter','white'),('initial','black')]
    manifest={'clock':[180,2],'seeds':{'white':455871291,'black':455871292},'schedule':schedule,
              'role':'Mac source operational checks; isolated from the Linux selection and strength panels'}
    (out/'plan.json').write_text(json.dumps(manifest,indent=2)+'\n')
    with tempfile.TemporaryDirectory() as tmp:
        scratch=Path(tmp).resolve()
        original=build.ROOT/'dist/fogitos-v7-tactical32.zip'
        assert sha(original.read_bytes())==PARENT
        build.build(scratch)
        for mode in ('v7','filter','initial'):
            dest=scratch/mode
            with ZipFile(original) as z:z.extractall(dest)
            if mode=='v7':
                subprocess.run(['c++','-O3','-std=c++17','-pthread',dest/'native/brain.cpp','-o',dest/'bin/brain'],check=True)
            else:
                shutil.copy2(scratch/'brain',dest/'bin/brain')
            (dest/'bin/brain').chmod(0o755)
            shutil.copy2(build.ROOT/'results/arena-openings-v1/reference/assets/stockfish14',dest/'bin/stockfish14')
            (dest/'thp_policy.py').write_text("def configure(**kw): return {'host':'darwin','supported':False}\n")
        results=[]
        for arm,side in schedule:
            path=out/(arm+'-'+side);path.mkdir()
            commands=[];names=[]
            for seat in ('white','black'):
                mode=arm if seat==side else 'v7'
                names.append(mode)
                env=['env','-u','FOGITOS_PRIVATE_INITIAL','-u','FOGITOS_AVERAGE_SETTLED',
                     '-u','FOGITOS_EXACT_BELIEF','-u','FOGITOS_PRICE_SIGHTING','-u','FOGITOS_NIGHT']
                if mode!='v7':env.extend(k+'='+v for k,v in flags(mode).items())
                commands.append([*env,'PATH='+str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'],
                    'bash',str(scratch/mode/'run.sh'),'--seed',str(manifest['seeds'][seat]),
                    '--metrics',str(path/(seat+'.jsonl'))])
            match=referee.run_match(*commands,base=180,increment=2,match_id=path.name,white_name=names[0],black_name=names[1])
            write_gz(path/'replay.json.gz',match)
            audit_replay(match,[180,2])
            if match.get('failedSide'):raise RuntimeError(match['reason'])
            log=list(map(json.loads,(path/(side+'.jsonl')).read_text().splitlines()))
            played=match['frames'][1+int(side=='black')::2]
            assert len(played)-1<=len(log)<=len(played) and all(r['move']==f['move'] for r,f in zip(log,played))
            searched=[r for r in log if r['decisionSource']=='search']
            assert searched and all(r['tacticalEnabled'] and r['combinedBelief'] and ('splitInitializations' in r)==(arm=='initial') for r in searched)
            result={'arm':arm,'color':side,'result':match['result'],'reason':match['reason'],'plies':len(match['frames'])-1,
                    'points':{'1-0':int(side=='white'),'0-1':int(side=='black'),'1/2-1/2':.5}[match['result']],
                    'searchTurns':len(searched),'splitTurns':sum(t.get('splitInitializations',0)>0 for t in searched),
                    'endBank':match['frames'][-1]['clocks'][int(side=='black')]}
            results.append(result);(path/'result.json').write_text(json.dumps(result,indent=2)+'\n')
            print(result,flush=True)
        (out/'result.json').write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__':
    with compute_slot('Mac source playing check, shared initial policy'):
        run(build.ROOT/'results/local-v8-policy-games-2026-11-24-v1')
