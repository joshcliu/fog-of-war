"""Verify all finite-game state and time matched native 256-iteration blocks."""
import gzip
import json
from pathlib import Path
import random
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_fused_solver.build import build
from benchmarks.paper_clock.study import sha,save
from benchmarks.v5_deadline_reserve.study import read


def main(path):
    plan=read(path);source=ROOT/plan['frontiers']
    assert read(source/'summary.json')['verifiedIdenticalFrontiers']==12
    out=ROOT/'results'/plan['id'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    build(ROOT/plan['parent'],out)
    include=ROOT/'benchmarks/rc1_solver_frontier'
    subprocess.run(['c++','-std=c++17','-O3','-pthread','-I',out/'sources','-I',include,HERE/'bench.cpp','-o',out/'bench'],check=True)
    subprocess.run([out/'bench','fixture','fused','check','-'],check=True)
    cases=sorted(source.glob('*/report.json'));assert len(cases)==12
    rows=[]
    for report in cases:
        d=report.parent;case=read(report)
        with TemporaryDirectory() as tmp:
            temp=Path(tmp);snap=temp/'input'
            with gzip.open(d/'frontier.txt.gz','rb') as f,snap.open('wb') as dest:shutil.copyfileobj(f,dest)
            assert sha(snap)==case['snapshot']
            for mode in ('parent','fused'):
                subprocess.run([out/'bench',snap,mode,'check',temp/mode],check=True)
                assert (temp/(mode+'.policy')).read_bytes()==(d/'frontier.txt.reference').read_bytes()
            digests={}
            for kind in ('policy','state','transient'):
                digests[kind]=sha(temp/('fused.'+kind))
                assert digests[kind]==sha(temp/('parent.'+kind)),(d,kind)
            order=['parent','fused','fused','parent']
            if random.Random(d.name).getrandbits(1):order=['fused','parent','parent','fused']
            timers={k:[] for k in ('parent','fused')}
            for mode in order:
                sec=float(subprocess.check_output([out/'bench',snap,mode,'time','-'],text=True))
                assert sec>0;timers[mode].append(sec)
        gain=1-median(timers['fused'])/median(timers['parent'])
        rows.append(dict(case=d.name,hashes=digests,snapshot=case['snapshot'],nodes=case['nodes'],seconds=timers,order=order,gain=gain))
        save(out/(d.name+'.json'),rows[-1]);print(d.name,round(gain,4),flush=True)
    mid=median(r['gain'] for r in rows);faster=sum(r['gain']>0 for r in rows)
    save(out/'summary.json',dict(cases=len(rows),allTracesExact=True,allSerializedStatesExact=True,fixturePassed=True,
        faster=faster,medianTimeSaved=mid,qualifies=mid>=.1 and faster>=8,
        hashes={str(f.relative_to(ROOT)):sha(f) for f in (path,Path(__file__).resolve(),HERE/'bench.cpp',HERE/'build.py',HERE/'joint_pass.inc',include/'frontier.hpp')}))
    print((out/'summary.json').read_text())


if __name__=='__main__':main(Path(sys.argv[1]).resolve())
