"""Capture and re-solve time-built native information-set games on private transcripts."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock.study import save,sha
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v5_deadline_reserve.study import read

SIDES=('white','black')


def build(parent,out):
    src=out/'sources';src.mkdir()
    for f,h in read(parent/'build.json')['sources'].items():
        assert sha(parent/'sources'/f)==h
        shutil.copyfile(parent/'sources'/f,src/f)
    for f in ('frontier.hpp','replay.cpp'):shutil.copyfile(HERE/f,src/f)
    path=src/'search.hpp'
    code=replace(path.read_text(),'    bool king_sampling=false;',
                 '    std::function<void(Search&)> capture_frontier;\n    bool king_sampling=false;')
    path.write_text(replace(code,'construct(belief,history);phase="solve";',
                            'construct(belief,history);if(capture_frontier)capture_frontier(*this);phase="solve";'))
    path=src/'brain.cpp'
    code=replace(path.read_text(),'using namespace obscuro;', '#include "frontier.hpp"\nusing namespace obscuro;')
    anchor='                        int rounds=prefix?4:opt.rounds;'
    code=replace(code,anchor,'''                        const char* at = std::getenv("FOW_FRONTIER_TURN");
                        if(at && seq == std::stoul(at)) {
                            bot->search->capture_frontier = [](Search& s) {
                                std::string path = std::getenv("FOW_FRONTIER_FILE");
                                frontier::dump(s,path);
                                frontier::trace(s,path+".reference");
                                throw frontier::Complete();
                            };
                        }
'''+anchor)
    path.write_text(replace(code,'    }catch(const std::exception& e){','    }catch(const frontier::Complete&){return 0;}catch(const std::exception& e){'))
    for source,name in [('brain.cpp','capture'),('replay.cpp','replay')]:
        subprocess.run(['c++','-std=c++17','-O3','-pthread',src/source,'-o',out/name],check=True)
    save(out/'build.json',{'sources':{f.name:sha(f) for f in src.iterdir()},'capture':sha(out/'capture'),'replay':sha(out/'replay')})


def selection(plan):
    selected=[]
    for panel,path in plan['panels'].items():
        pool=[]
        pattern='*' if panel=='submitted' else 'reserve-*'
        for d in sorted((ROOT/path).glob(pattern)):
            if not d.is_dir(): continue
            rec=read(d/'receipt.json');cmds=rec['commands']
            seats=[i for i,c in enumerate(cmds) if '--brain' in c and c[c.index('--brain')+1].endswith('/'+plan['parent']+'/brain')]
            assert len(seats)==1
            seat=seats[0];seed=int(cmds[seat][cmds[seat].index('--seed')+1]);family=read(d/'spec.json')['seed']
            with gzip.open(d/(SIDES[seat]+'.jsonl.gz'),'rt') as f:
                for turn,line in enumerate(f,1):
                    if turn>12:break
                    r=json.loads(line)
                    if r['decisionSource']!='search' or r['overflowUpdates'] or r['positions']>8192:break
                    if turn>=5 and r['carriedWorlds']>=32:
                        order=sha256(f'frontier/{panel}/{d.name}/{turn}'.encode()).hexdigest()
                        pool.append((order,dict(panel=panel,game=str(d.relative_to(ROOT)),seat=seat,seed=seed,family=family,turn=turn,
                            archivedCarried=r['carriedWorlds'],positions=r['positions'])))
        families=set()
        for _,r in sorted(pool):
            if r['family'] in families:continue
            selected.append(r);families.add(r['family'])
            if len(families)==6:break
        assert len(families)==6
    return selected


def policy(path):
    result={}
    for line in path.read_text().splitlines():
        words=line.split();t=int(words[0])
        actions=words[3::3];raw=list(map(float,words[4::3]));play=list(map(float,words[5::3]))
        assert len(set(actions))==len(raw)==len(play) and abs(sum(play)-1)<1e-9 and abs(sum(raw)-1)<1e-9
        result[t]=dict(value=float(words[2]),raw=dict(zip(actions,raw)),play=dict(zip(actions,play)),
                       top=actions[max(range(len(play)),key=play.__getitem__)])
    assert list(result)==[1,16,64,256]
    return result


def measure(out,c):
    d=out/(c['panel']+'-'+str(c['family']));d.mkdir();snapshot=d/'frontier.txt'
    seat=c['seat'];side=SIDES[seat]
    with gzip.open(ROOT/c['game']/'replay.json.gz','rt') as f:frames=json.load(f)['frames']
    packets=[]
    for seq in range(1,c['turn']+1):
        ply=2*(seq-1)+seat
        packets.append(wire(seq,'-' if seq==1 else frames[ply-1]['move'],'-',1200.,time.monotonic()+900.,
            [frames[i][side] for i in range(0 if seq==1 else ply-1,ply+1)]))
    env=dict(os.environ,FOW_FRONTIER_TURN=str(c['turn']),FOW_FRONTIER_FILE=str(snapshot))
    proc=subprocess.run([out/'capture','candidate',side[0],str(c['seed']),ROOT/'reference/assets/stockfish14','0'],
        env=env,input=b''.join(packets),capture_output=True,timeout=900)
    (d/'stderr.txt').write_bytes(proc.stderr);proc.check_returncode()
    lines=proc.stdout.splitlines();assert lines[0]==b'READY' and len(lines)==c['turn']
    previous=list(map(json.loads,lines[1:]));assert all(r['positions']>0 and not r['empty'] and r['choice']!='-' for r in previous)
    save(d/'prefix.json',previous)
    for name in ('warm','cold'):
        subprocess.run([out/'replay',snapshot,name,d/name],check=True)
    assert (d/'warm').read_bytes()==(d/'frontier.txt.reference').read_bytes()
    warm,cold=[policy(d/name) for name in ('warm','cold')]
    with snapshot.open() as f:header=f.readline().split()
    digest=sha(snapshot)
    with snapshot.open('rb') as src,gzip.open(d/'frontier.txt.gz','wb',compresslevel=3) as dest:shutil.copyfileobj(src,dest)
    with gzip.open(d/'frontier.txt.gz','rb') as f:assert sha256(f.read()).hexdigest()==digest
    snapshot.unlink()
    def tv(a,b):return sum(abs(a[k]-b[k]) for k in a)/2
    row=dict(**c,snapshot=digest,infos=int(header[2]),nodes=int(header[3]),groups=int(header[4]),
        warm=warm,cold=cold,lateWarmTV=tv(warm[64]['raw'],warm[256]['raw']),
        cold256TV=tv(warm[256]['raw'],cold[256]['raw']))
    save(d/'report.json',row)
    return row


def main(path):
    plan=read(path);out=ROOT/'results'/plan['id'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    cases=selection(plan);save(out/'selection.json',cases)
    build(ROOT/plan['parent'],out)
    reports=[]
    with ThreadPoolExecutor(max_workers=2) as workers:
        for f in as_completed([workers.submit(measure,out,c) for c in cases]):
            r=f.result();reports.append(r);print(r['panel'],r['family'],r['nodes'],flush=True)
    summary=dict(cases=len(reports),verifiedIdenticalFrontiers=len(reports),nodes=[min(r['nodes'] for r in reports),median(r['nodes'] for r in reports),max(r['nodes'] for r in reports)],
        warm16to256MovesChanged=sum(r['warm'][16]['top']!=r['warm'][256]['top'] for r in reports),
        warm64to256MovesChanged=sum(r['warm'][64]['top']!=r['warm'][256]['top'] for r in reports),
        coldAt256MovesChanged=sum(r['warm'][256]['top']!=r['cold'][256]['top'] for r in reports),
        warm64to256RawTVAbove01=sum(r['lateWarmTV']>.01 for r in reports),
        coldAt256RawTVAbove01=sum(r['cold256TV']>.01 for r in reports),
        sources={str(f.relative_to(ROOT)):sha(f) for f in [path,Path(__file__).resolve(),HERE/'frontier.hpp',HERE/'replay.cpp',ROOT/'reference/assets/stockfish14']})
    save(out/'summary.json',summary)
    print(json.dumps(summary))


if __name__=='__main__': main(Path(sys.argv[1]).resolve())
