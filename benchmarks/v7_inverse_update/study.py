"""Grade an exact inverse-observation filter on large-support private prefixes."""
from collections import Counter
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_inverse_update import build
from benchmarks.v7_information_cost import expert_work as expert
from benchmarks.v7_information_cost import refinement
from benchmarks.v7_opening_clocks import prepared_reply_study as v7
from benchmarks.greek_gift_model.prepare_defense import ROOT, compute_slot, hash_file, read, save

HERE = Path(__file__).resolve().parent
PLAN = HERE/'protocol.json'
OUT = ROOT/'results'/read(PLAN)['id']
MODES = ('native','compiled','inverse')


def select():
    counts=Counter()
    entries=[]
    for case in read(expert.OUT/'roster.json'):
        key=(case['panel'],case['side'])
        if counts[key]<3:
            entries.append(case)
            counts[key]+=1
    assert len(counts)==4 and all(n==3 for n in counts.values())
    return entries


def stream(case):
    frames=expert.get_frames(case)
    target=case['ply']+2
    if target>=len(frames)-1:
        return None
    events=[]
    side=case['side']
    for i in range(target+1):
        events.append(frames[i][side])
        if i==case['ply']:
            first=len(events)
        if i<target and i%2==int(side=='black'):
            events.append('move '+frames[i+1]['move'])
    return events,first


def verify_player(roster):
    selected=read(ROOT/'submission/selected/current.json')
    archive=ROOT/selected['archive']
    assert hash_file(archive)==selected['sha256']
    source=OUT/'native'
    source.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith('native/') and not name.endswith('/'):
                (source/Path(name).name).write_bytes(z.read(name))
        assert Path(v7.player.__file__).read_bytes()==z.read('player.py')
        for name in ('0.npz','1.npz'):
            assert (v7.MODEL/name).read_bytes()==z.read('model/'+name)
    assert hash_file(source/'belief.cpp')==read(ROOT/'benchmarks/v7_compiled_view/protocol.json')['beliefSha256']
    shutil.copyfile(OUT/'belief.cpp',source/'belief.cpp')
    enhanced=OUT/'brain'
    subprocess.run(['c++','-std=c++17','-O3','-pthread',source/'brain.cpp','-o',enhanced],check=True)
    pristine=v7.OUT/'pristine'
    pins=read(v7.OUT/'build.json')
    assert hash_file(pristine)==pins['pristine'] and hash_file(v7.ENGINE)==pins['stockfish']
    inference=refinement.PREVIOUS/'inference/benchmarks/v6_tactical_sampler/server.py'
    with ZipFile(archive) as z:
        assert inference.read_bytes()==z.read('benchmarks/v6_tactical_sampler/server.py')
    os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(v7.MODEL),
                      FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(inference))
    results={}
    for color in ('white','black'):
        case=next(c for c in roster if c['side']==color)
        frames=expert.get_frames(case)
        expected=None
        for mode in ('pristine','default','compiled','inverse'):
            if mode in ('pristine','default'):
                os.environ.pop('FOGITOS_INVERSE_UPDATE',None)
            else:
                os.environ['FOGITOS_INVERSE_UPDATE']=mode
            args=SimpleNamespace(brain=str(pristine if mode=='pristine' else enhanced),engine=str(v7.ENGINE),seed=case['seed'],rounds=12)
            worker=v7.player.Worker(args,'candidate',color[0])
            rows=[]
            try:
                for turn in range(1,7):
                    ply=2*(turn-1)+int(color=='black')
                    moves=[f[color] for f in frames[max(0,ply-1):ply+1]]
                    end=time.monotonic()+90.
                    ack=frames[ply-1]['move'] if turn>1 else '-'
                    worker.send(v7.player.wire(turn,ack,'-',frames[ply]['clocks'][int(color=='black')],end,moves))
                    event=worker.read(end)
                    assert event and event['seq']==turn and not event['empty'] and not event['samplerExpired']
                    rows.append({k:event[k] for k in ('choice','strategy','positions','rootWorlds','iterations','expansions')})
            finally:
                worker.close()
            if expected is None: expected=rows
            assert rows==expected,(color,mode)
        results[color]=dict(game=case['id'],rows=rows)
    save(OUT/'player-parity.json',dict(binary=hash_file(enhanced),pristine=hash_file(pristine),archive=selected['sha256'],seats=results))


def measure(case,i):
    folder=OUT/case['id']
    folder.mkdir()
    packet=stream(case)
    if not packet:
        return dict(id=case['id'],reason='no next own decision')
    events,first=packet
    wire='\n'.join(events)+'\n'
    order=MODES[i%3:]+MODES[:i%3]
    ref=None
    trials=[]
    for index,mode in enumerate(order+order[::-1]):
        env=dict(os.environ,FOGITOS_INVERSE_UPDATE=mode)
        result=subprocess.run([OUT/'probe',mode,case['side'],str(case['seed'])],input=wire,text=True,capture_output=True,env=env,timeout=300)
        (folder/f'{index}-{mode}.txt').write_text(result.stdout+result.stderr)
        result.check_returncode()
        rows=[line.split() for line in result.stdout.splitlines()]
        assert len(rows)==len(events) and int(rows[first-1][5])==case['positions']
        identity=[r[2:11] for r in rows]
        if ref is None: ref=identity
        assert identity==ref,(case['id'],mode,index)
        trials.append(dict(mode=mode,seconds=sum(float(r[0]) for r in rows[first:]),prefix=sum(float(r[0]) for r in rows),
                           considered=int(rows[-1][10]),skipped=int(rows[-1][11])))
    med={m:median(t['seconds'] for t in trials if t['mode']==m) for m in MODES}
    return dict(id=case['id'],side=case['side'],panel=case['panel'],wire=sha256(wire.encode()).hexdigest(),trials=trials,
                seconds=med,skipped=next(t['skipped'] for t in trials if t['mode']=='inverse'),considered=trials[0]['considered'])


def main():
    OUT.mkdir()
    shutil.copyfile(PLAN,OUT/'protocol.json')
    inputs=select()
    save(OUT/'roster.json',inputs)
    build.build(OUT)
    run=subprocess.run([OUT/'probe','contract'],capture_output=True,text=True)
    (OUT/'contract.txt').write_text(run.stdout+run.stderr)
    run.check_returncode()
    verify_player(inputs)
    results=[]
    for i,case in enumerate(inputs):
        row=measure(case,i)
        save(OUT/case['id']/'result.json',row)
        results.append(row)
        print(case['id'],row.get('seconds',row.get('reason')),flush=True)
    measured=[r for r in results if 'seconds' in r]
    total={m:sum(r['seconds'][m] for r in measured) for m in MODES}
    groups={panel:sum(r['seconds']['compiled']-r['seconds']['inverse'] for r in measured if r['panel']==panel) for panel in expert.PANELS}
    faster=sum(r['seconds']['inverse']<r['seconds']['compiled'] for r in measured)
    gain=1-total['inverse']/total['compiled']
    passed=len(measured)>=8 and faster>=ceil(2*len(measured)/3) and gain>=.15 and min(groups.values())>0
    save(OUT/'result.json',dict(cases=results,measured=len(measured),faster=faster,seconds=total,relativeToCompiled=gain,
                               panelSecondsSaved=groups,passed=passed))
    print('measured',len(measured),'faster',faster,'times',total,'passed',passed)


if __name__=='__main__':
    with compute_slot('Test exact inverse-observation filtering against frozen v7 and its compiled predicate'):
        main()
