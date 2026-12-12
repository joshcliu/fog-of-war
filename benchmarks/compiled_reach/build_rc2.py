"""Build the original Fogitos solver with a compiled traversal and verify Linux throughput."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.opponent_slip.native import replace
from benchmarks.compiled_reach.native_rc2 import changed
from benchmarks.submission_composition.study import read, save, sha, unpack
import referee

NAME='Fogitos Compiled Reach RC2'
LIB='sources/misty/fow_rust/src/lib.rs'
ARCHIVE='fogitos-compiled-reach-rc2.zip'


def package(plan,out):
    original=ROOT/plan['parent']
    tmp=ROOT/'.build'/plan['id']
    tmp.mkdir(exist_ok=False)
    unpack(original,tmp/'parent',plan['parentSha256'])
    source=tmp/'rust'
    shutil.copytree(tmp/'parent/sources/misty/fow_rust',source)
    lib=source/'src/lib.rs'
    lib.write_text(changed(lib.read_text()))
    rust=ROOT/plan['rustBase']
    python=ROOT/plan['python']
    env=dict(os.environ, PATH=str(rust/'cargo/bin')+os.pathsep+os.environ['PATH'],
             RUSTUP_HOME=str(rust/'rustup'),CARGO_HOME=str(rust/'cargo'),CARGO_BUILD_JOBS='4',
             PYO3_PYTHON=str(python),CARGO_TARGET_DIR=str(tmp/'target'))
    with (out/'build.log').open('x') as f:
        subprocess.run([python.parent/'maturin','build','--release','--locked','--offline','--interpreter',
                        python,'--out',tmp/'wheels'],cwd=source,env=env,stdout=f,stderr=f,check=True,timeout=600)
    wheel,=(tmp/'wheels').glob('*.whl')
    with zipfile.ZipFile(wheel) as z:
        so,=(n for n in z.namelist() if n.startswith('fow_rust/') and n.endswith('.so'))
        binary=z.read(so)
    archive=out/ARCHIVE
    with zipfile.ZipFile(original) as parent,zipfile.ZipFile(archive,'x') as candidate:
        manifest=json.loads(parent.read('package-manifest.json'))
        native,=(n for n in manifest['files'] if n.startswith('correctness/native/') and n.endswith('.so'))
        launcher=replace(parent.read('launch.py').decode(),'Fogitos v5 — combined correctness repair',NAME)
        changes={native:binary,LIB:lib.read_bytes(),'launch.py':launcher.encode()}
        for n,b in changes.items():
            manifest['files'][n]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
        manifest.update(candidate=NAME,baseArchiveSha256=sha(original),experimental=True)
        changes['package-manifest.json']=(json.dumps(manifest,indent=2)+'\n').encode()
        for info in parent.infolist():
            candidate.writestr(info,changes[info.filename] if info.filename in changes else parent.read(info))
    unpack(archive,tmp/'candidate',sha(archive))
    return tmp,archive


def study(plan):
    with compute_slot(plan['id']):
        out=ROOT/plan['output']
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',plan)
        def check():
            for name,h in plan['hashes'].items():
                assert sha(ROOT/name)==h,name
        check()
        try:
            tmp,archive=package(plan,out)
            python=ROOT/plan['python']
            def probe(mode,case,order,filename):
                destination=out/filename
                subprocess.run([python,'-B',Path(__file__).with_name('probe_rc2.py'),
                                tmp/mode/'correctness/native',case,order,destination],check=True,timeout=180)
                return read(destination)
            affinity=sorted(os.sched_getaffinity(0))
            os.sched_setaffinity(0,{affinity[0]})
            modes=['parent','candidate']
            oracle=[probe(mode,'oracle','original',mode+'-oracle.json') for mode in modes]
            assert oracle[0]==oracle[1] and oracle[0]['passed']
            groups=[]
            for i,case in enumerate(plan['cases']):
                measured={mode:[] for mode in modes}
                expected=None
                for repeat in range(4):
                    for mode in (modes if (repeat+i)%2==0 else modes[::-1]):
                        row=probe(mode,ROOT/case,'reverse' if i%2 else 'original',f'graph-{i}-{repeat}-{mode}.json')
                        if expected is None:
                            expected=row['hashes']
                        assert row['hashes']==expected and row['cpu']==[affinity[0]]
                        measured[mode].append(row['seconds'])
                ratio=statistics.median(measured['parent'])/statistics.median(measured['candidate'])
                groups.append(dict(case=case,seconds=measured,speedup=ratio))
            os.sched_setaffinity(0,affinity)
            opening={}
            for mode in modes:
                metrics=out/(mode+'.jsonl')
                bot=referee.Bot([str(python),'-I','-S','-B',str(tmp/mode/'launch.py'),'--metrics',
                                 str(metrics),'--seed',str(plan['preflightSeed'])],True,180,2)
                try:
                    board=referee.FowBoard()
                    bot.observe(referee.observation(board,True),0)
                    move,elapsed=bot.move(180)
                finally:
                    bot.close()
                row,=map(json.loads,metrics.read_text().splitlines())
                assert row['error'] is None and row['kingGuard']['completed'] and row['move']==move
                assert move in {m.uci() for m in referee.fow_moves(board)}
                opening[mode]=dict(move=move,seconds=elapsed,iterations=row['iterations'])
            ratios=[r['speedup'] for r in groups]
            passed=statistics.median(ratios)>=1.20 and sum(v>1 for v in ratios)>=6 and min(ratios)>=.9
            check()
            save(out/'qualification.json',dict(passed=passed,archive=sha(archive),bytes=archive.stat().st_size,
                 oracle=oracle[0]['passes'],transactionalRejections=oracle[0]['transactionalRejections'],
                 handledIntegrationFailures=oracle[0]['routed'],mutationSnapshots=len(oracle[0]['mutationSnapshots']),fixedGraphParity=True,graphs=groups,medianSpeedup=statistics.median(ratios),
                 faster=sum(v>1 for v in ratios),slowest=min(ratios),opening=opening,cpus=affinity))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--plan',type=Path,required=True)
    study(read(p.parse_args().plan))
