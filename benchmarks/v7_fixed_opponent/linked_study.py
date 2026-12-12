"""Replace v7's modeled opponent replies by replies from its private protocol worker."""
from collections import Counter, defaultdict
from contextlib import closing
import gzip
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_fixed_opponent import linked_replies as linked, study as parent
from benchmarks.v7_shadow_reply import study as private

native=parent.native
ROOT=parent.ROOT
ID='local-v7-linked-private-replies-2026-11-27-v1'
PLAN=ROOT/'benchmarks/plans'/(ID+'.json')
OUT=ROOT/'results'/ID
HEADER=Path(__file__).with_name('reply_inputs.hpp')
SIDES=('white','black')
write=native.write


def read(path):
    return json.loads(path.read_bytes())


def transposition_fixture():
    """Same White inputs and full board, different Black memory of its own moves."""
    after=[]
    for first,second in [('g8f6','b8c6'),('b8c6','g8f6')]:
        board=linked.forecast.referee.FowBoard()
        views=[linked.forecast.referee.observation(board,True)]
        for name in ('g1f3',first,'g2g3',second):
            board.push(board.parse_uci(name))
            views.append(linked.forecast.referee.observation(board,True))
        after.append((linked.fen(board),views,[first,second]))
    assert after[0][:2]==after[1][:2] and after[0][2]!=after[1][2]
    return dict(fen=after[0][0],whiteSights=after[0][1],blackMoves=[r[2] for r in after])


def register():
    corpus=parent.SOURCE
    source=read(corpus/'protocol.json')
    assert source['clock']==[180,2] and source['release']==native.digest(native.fixtures.ZIP)
    base=read(parent.PLAN)
    files=[Path(__file__),HEADER,Path(linked.__file__),Path(linked.forecast.__file__),
           Path(private.__file__),Path(parent.__file__),Path(native.__file__),native.HERE/'response.hpp',
           Path(linked.forecast.referee.__file__),
           ROOT/'benchmarks/v5_deadline_reserve/player.py',ROOT/'benchmarks/v6_tactical_sampler/verify_release.py',
           ROOT/'benchmarks/v6_tactical_sampler/server.py',ROOT/'benchmarks/v6_tactical_sampler/cpu_model.py',
           ROOT/'benchmarks/v6_simulated_belief/data.py',native.fixtures.ZIP,parent.PLAN,corpus/'protocol.json',
           ROOT/base['brain'],ROOT/base['engine'],ROOT/base['model']/'0.npz',ROOT/base['model']/'1.npz']
    pairs=defaultdict(dict)
    for case in source['origins']:
        if case['split']!='development' or case['turn'] not in (5,9):
            continue
        folder=corpus/'forks'/str(case['index'])
        evidence=[folder/f for f in ('choice-before-outcome.json','prefix.json.gz','receipt.json','pair-0.json','pair-1.json')]
        if not all(f.is_file() for f in evidence):
            continue
        choices=read(evidence[0])
        if not choices['enrolled']:
            continue
        with gzip.open(evidence[1],'rt') as stream:
            board=json.load(stream)['frames'][-1]['board']
        values={'p':1,'n':3,'b':3,'r':5,'q':9}
        balance=sum((1 if sq.isupper() else -1)*values.get(sq.lower(),0) for sq in board)
        if abs(balance)<=2:
            pairs[case['block']][case['side']]=(case,evidence)
    cases=[]
    for block,seats in sorted(pairs.items()):
        if set(seats)!={0,1}:
            continue
        for seat in (0,1):
            c,evidence=seats[seat]
            files.extend(evidence)
            cases.append(c)
    assert len(cases)>=12 and len({tuple(c['opening']) for c in cases})==len(cases)//2
    pins={str(f.relative_to(ROOT)):native.digest(f) for f in files}
    for path in pins.keys() & base['pins'].keys():
        assert pins[path]==base['pins'][path]
    write(PLAN,dict(id=ID,cases=cases,pins=pins,fixture=transposition_fixture(),
        brain=base['brain'],engine=base['engine'],model=base['model'],rounds=32,particles=128,maxQueries=4,
        seed=3653100011,bootstrap=3653300001,
        population='All locally complete, enrolled development fork pairs on turns five or nine where both seats were within two material points at decision time. Equal weight per complete opening. Material is historical referee information for panel enrollment only. Exclude the reserved held-out corpus.',
        design='Two legal candidate moves already have two common-random-stream terminal continuations against submitted v7. Before joining those labels rebuild the acting private tree on the Mac at fixed work. Both comparisons retain identical root weights, leaf evaluations, later strategies and candidates. The control backs up the native reply law. The challenger spends up to four query transcripts, prioritized by possible change to the value difference. Join native synthetic fresh-board anchors to compatible trajectories reconstructed from acting sights and own actions only. Check exact endpoint FEN, suffix, observations and reply menu. Sample prefixes conditional on the anchor. Replay the published Linux release source using the frozen local native worker, ordinary timed search, independent seeds and a simulated 180+2 defender clock. Use its published move distribution. Keep the native forecast for unresolved replies or native refusal. Both computed choices share the same work; archive outcomes do not charge the offline preparation to a playing clock. Stop on provenance or input errors.',
        gate='All scheduled origins and both recorded future streams count, including zeros for unchanged choices. Require target to change at least four first moves versus the native-law control, at least .05 more mean points, a positive lower bound on the 95% paired opening bootstrap, and more points than keeping the original Linux choice. A pass earns fresh on-policy games at actual clock cost. A failure supplies no new checkpoint. Report gains and costs by changed outcomes, both seats, support and time.'))


def build():
    src=OUT/'source'
    src.mkdir()
    with ZipFile(native.fixtures.ZIP) as archive:
        for member in archive.namelist():
            p=Path(member)
            if p.parent==Path('native') and p.suffix in ('.hpp','.inc','.cpp'):
                with archive.open(member) as original,(src/p.name).open('xb') as dest:
                    shutil.copyfileobj(original,dest)
    shutil.copyfile(native.HERE/'response.hpp',src/'support.hpp')
    shutil.copyfile(HEADER,src/HEADER.name)
    f=src/'brain.cpp'
    text=native.replace(f.read_text(),'using namespace obscuro;',
        '#include "support.hpp"\n#include "reply_inputs.hpp"\nusing namespace obscuro;')
    marker='        while(std::getline(std::cin,line)){'
    text=native.replace(text,marker,marker+'''
            if(line.rfind("LABREPLIES ",0)==0){
                if(!bot || empty)throw std::logic_error("missing private search");
                std::array<std::string,2> names;std::istringstream args(line.substr(11));
                if(!(args>>names[0]>>names[1]))throw std::logic_error("missing candidates");
                reply_inputs::describe(*bot,names,std::cout);continue;
            }''')
    f.write_text(text)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',f,'-o',OUT/'reader'],check=True)


def private_readout(p,case,sights,own,banks,moves):
    side=case['side']
    seed=p['seed']+2048*case['index']
    args=SimpleNamespace(brain=str(OUT/'reader'),engine=str(ROOT/p['engine']),rounds=p['rounds'],seed=seed)
    with closing(native.Worker(args,'candidate',SIDES[side][0])) as worker:
        for n,i in enumerate(range(side,len(sights),2),1):
            end=time.monotonic()+180
            worker.send(native.wire(n,own[i-2] if i>=2 else '-','-',banks[n-1],end,sights[max(0,i-1):i+1]))
            row=worker.read(end+3)
            assert row and row['seq']==n
        if row['choice']=='-':
            return None
        worker.send(('LABREPLIES '+' '.join(moves)+'\n').encode())
        raw=worker.read(time.monotonic()+120)
        assert raw is not None
        return raw if raw['roots'] else None


def query_worker(p,side,path,menu,seed):
    args=SimpleNamespace(brain=str(ROOT/p['brain']),engine=str(ROOT/p['engine']),rounds=0,seed=seed)
    bank=180.
    with closing(native.Worker(args,'candidate',SIDES[side][0])) as worker:
        for n,i in enumerate(range(side,len(path.views),2),1):
            previous=path.own[i-1] if i>=2 else '-'
            assert previous is not None
            start=time.monotonic()
            worker.send(native.wire(n,previous,'-',bank,start+bank-.05,path.views[max(0,i-1):i+1]))
            row=worker.read(start+bank+2)
            assert row and row['seq']==n
            bank-=time.monotonic()-start
            if bank<=0:
                raise RuntimeError('simulated defender exhausted its clock')
            bank+=2.
    assert i==len(path.views)-1
    if row['choice']=='-':
        return None
    dist=row['strategy']
    assert row['choice'] in menu and set(dist)<=set(menu)
    return [dist.get(m,0.) for m in menu]


def predict(p,case):
    folder=parent.SOURCE/'forks'/str(case['index'])
    choices=read(folder/'choice-before-outcome.json')
    moves=[choices['native'],choices['alternative']]
    side=case['side']; seat=SIDES[side]
    with gzip.open(folder/'prefix.json.gz','rt') as f:
        frames=json.load(f)['frames']
    ply=len(frames)-1
    assert ply==2*(case['turn']-1)+side
    sights,own=private.private_inputs(frames,seat,ply)
    banks=[frames[i]['clocks'][side] for i in range(side,len(frames),2)]
    del frames
    tick=time.monotonic()
    raw=private_readout(p,case,sights,own,banks,moves)
    receipt=dict(index=case['index'],side=side,block=case['block'],moves=moves)
    if raw is None:
        return receipt|dict(native=0,target=0,calls=0,applied=[],status='no private support')
    seed=p['seed']+2048*case['index']
    histories=linked.Histories(seat,sights,own,p['particles'],seed+1)
    replies=[]
    def query(path,menu):
        pi=query_worker(p,1-side,path,menu,seed+32+len(replies))
        replies.append(dict(views=path.views,own=path.own,actions=menu,policy=pi))
        return pi
    result=linked.compare(raw,moves,histories,query,seed+2,p['maxQueries'])
    graph=OUT/f"readout-{case['index']}.json.gz"
    with graph.open('xb') as f:
        f.write(gzip.compress(json.dumps(raw).encode(),mtime=0))
    return receipt|result|dict(status='priced',rootCount=raw['roots'],elapsed=time.monotonic()-tick,
                               tree=native.digest(graph),queries=replies)


def grade(p,sealed):
    ledger=[]
    for case,row in zip(p['cases'],read(sealed),strict=True):
        folder=parent.SOURCE/'forks'/str(case['index'])
        receipt=read(folder/'receipt.json')
        assert row['index']==case['index'] and receipt['split']=='development'
        assert row['moves']==[receipt[k] for k in ('native','alternative')]
        for i,seed in enumerate(case['futureSeeds']):
            branches=read(folder/f'pair-{i}.json')
            logged=receipt['replicates'][i]
            assert logged['seed']==seed
            pay=[]
            for arm in ('native','alternative'):
                o=branches[arm]['outcome']
                assert o==logged['outcomes'][arm] and not o['failedSide']
                pay.append(parent.points(o['result'],case['side']))
            ledger.append(dict(index=row['index'],block=row['block'],side=row['side'],stream=i,
                               ordinary=pay[0],native=pay[row['native']],target=pay[row['target']]))
    write(OUT/'ledger.json',ledger)
    groups=defaultdict(list)
    for v in ledger:
        groups[v['block']].append(v['target']-v['native'])
    assert all(len(v)==4 for v in groups.values())
    diffs=list(map(mean,groups.values()))
    rng=random.Random(p['bootstrap'])
    interval=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    picks=read(sealed)
    score=lambda roster:{a:sum(v[a] for v in roster) for a in ('ordinary','native','target')}
    stats=score(ledger)
    switches=sum(r['target']!=r['native'] for r in picks)
    return dict(protocol=native.digest(PLAN),sealed=native.digest(sealed),origins=len(picks),streams=len(ledger),
                switches=switches,queries=sum(r['calls'] for r in picks),repliesApplied=sum(len(r['applied']) for r in picks),
                scores=stats,bySeat={s:score([v for v in ledger if v['side']==i]) for i,s in enumerate(SIDES)},
                gains=sum(v['target']>v['native'] for v in ledger),costs=sum(v['target']<v['native'] for v in ledger),
                transfers=dict(Counter(f"{v['native']} to {v['target']}" for v in ledger)),
                pairedGain=mean(diffs),paired95=[interval[249],interval[9749]],
                qualifies=switches>=4 and mean(diffs)>=.05 and interval[249]>0 and stats['target']>stats['ordinary'])


def run():
    p=read(PLAN)
    assert all(native.digest(ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        build()
        assert transposition_fixture()==p['fixture']
        env=native.scorer_env(ROOT,sys.executable)|dict(FOW_PRIOR_MODEL=str(ROOT/p['model']),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
        os.environ.update(env)
        parity={s:native.check_native(s,[(ROOT/p['brain'],ROOT/p['engine'],env),(OUT/'reader',ROOT/p['engine'],env)]) for s in SIDES}
        write(OUT/'qualification.json',dict(parity=parity,reader=native.digest(OUT/'reader')))
        forecasts=[]
        for case in p['cases']:
            row=predict(p,case)
            write(OUT/f"decision-{case['index']}.json",row)
            forecasts.append(row)
        seal=OUT/'sealed.json'
        write(seal,forecasts)
        write(OUT/'result.json',grade(p,seal))
    except BaseException as exc:
        write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with native.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
