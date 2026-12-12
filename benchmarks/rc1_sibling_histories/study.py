"""Test alternative own moves witnessed by two indistinguishable opponent observations."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.paper_clock.study import sha,save

HERE=Path(__file__).resolve().parent
SIDES=('white','black')


def read(path):
    return json.loads(path.read_text())


def select(p):
    panels={}
    cases=[]
    for label,directory in p['panels'].items():
        census=Counter()
        by_seed={}
        for f in sorted((ROOT/directory/'match').glob('reserve-*/spec.json')):
            d=f.parent
            spec=read(f)
            seat=1-SIDES.index(spec['color'])
            side=SIDES[seat]
            cmd=read(d/'receipt.json')['commands'][seat]
            assert cmd[cmd.index('--brain')+1].endswith('/'+p['parent']+'/brain')
            with gzip.open(d/(side+'.jsonl.gz'),'rt') as stream: trace=list(map(json.loads,stream))
            census['games']+=1
            for i,r in enumerate(trace):
                if r['decisionSource']!='search' or r['overflowUpdates']:break
                if not (3<=i<=24 and r['freshWorlds'] and 8<=r['positions']<=8192 and trace[i-1]['positions']<=8192):continue
                prev=trace[i-1]
                census['eligibleTurns']+=1
                eligible=any(m!=prev['move'] and v>=.05 for m,v in prev['strategy'].items())
                census['supportedAlternativeBeforeLookingAtEnemyViews']+=eligible
                rank=hashlib.sha256(f"sibling-witness/v1/{label}/{d.name}/{i}".encode()).hexdigest()
                case=dict(panel=label,dir=str(d.relative_to(ROOT)),side=side,turn=i,seed=spec['seed'],rank=rank)
                if spec['seed'] not in by_seed or rank<by_seed[spec['seed']]['rank']:by_seed[spec['seed']]=case
        assert census['games']==50
        panels[label]=dict(census)
        cases.extend(by_seed.values())
    return panels,sorted(cases,key=lambda c:(c['panel'],c['seed']))


def legal(board):
    return {m.uci() for m in referee.fow_moves(board)}


def push_live(b,move):
    assert move in legal(b)
    b.push(b.parse_uci(move))
    assert b.halfmove_clock<8 and referee.outcome(b,Counter({referee.position_key(b):1})) is None


def check_witness(w,views,chosen,policy,side):
    parent=referee.FowBoard(w['parent'])
    color=side=='white'
    assert parent.turn==color and referee.observation(parent,color)==views[0]
    factual=parent.copy()
    alternate=parent.copy()
    assert chosen!=w['alternativeOwn']
    push_live(factual,chosen)
    push_live(alternate,w['alternativeOwn'])
    assert referee.observation(factual,color)==views[1]
    assert referee.observation(factual,not color)==referee.observation(alternate,not color)
    assert legal(factual)==legal(alternate)
    push_live(factual,w['reply'])
    push_live(alternate,w['reply'])
    assert referee.observation(factual,not color)==referee.observation(alternate,not color)
    assert referee.observation(factual,color)==views[2]
    assert factual.board_fen()!=alternate.board_fen()
    for b,key in ((factual,'factual'),(alternate,'alternative')):
        assert b.fen(en_passant='fen',promoted=True)==referee.FowBoard(w[key]).fen(en_passant='fen',promoted=True)
    if w['supported']: assert policy.get(w['alternativeOwn'],0)>=.05


def measure(case,p,out):
    d=ROOT/case['dir']
    side=case['side']
    seat=SIDES.index(side)
    index=case['turn']
    frames=json.load(gzip.open(d/'replay.json.gz'))['frames']
    trace=list(map(json.loads,gzip.open(d/(side+'.jsonl.gz'),'rt')))
    target=2*index+seat
    previous=trace[index-1]
    own=previous['move']
    assert previous['strategy'].get(own,0)>0
    inputs=[]
    for ply,frame in enumerate(frames[:target+1]):
        inputs.append('o '+frame[side])
        if ply%2!=seat:continue
        turn=(ply-seat)//2
        inputs.append('count '+str(trace[turn]['positions']))
        if turn==index-1:inputs.append('parents')
        if turn<index:
            assert trace[turn]['move']==frames[ply+1]['move']
            inputs.append('m '+trace[turn]['move'])
    for m,mass in previous['strategy'].items():inputs.append(f'p {m} {mass}')
    inputs.append('measure '+own+' '+frames[target-1][side])
    raw=subprocess.run([out/'probe',side,str(int(case['rank'][:16],16)),str(p['parents']),str(p['targets'])],
                       input='\n'.join(inputs)+'\n',text=True,capture_output=True,check=True)
    counts=None
    witnesses=[]
    views=[f[side] for f in frames[target-2:target+1]]
    for line in raw.stdout.splitlines():
        if line.startswith('T '):
            assert counts is None
            counts=dict(zip(('parents','targets','paths','reached','certified','structural','supported'),map(int,line.split()[1:]),strict=True))
        else:
            tag,gate,parent,alternative_own,reply,factual,alternative=line.split('\t')
            assert tag=='W'
            w=dict(supported=bool(int(gate)),parent=parent,alternativeOwn=alternative_own,
                   reply=reply,factual=factual,alternative=alternative)
            check_witness(w,views,own,previous['strategy'],side)
            witnesses.append(w)
    assert counts and 0<=counts['supported']<=counts['structural']<=counts['certified']<=counts['reached']<=counts['targets']
    for gate,label in ((True,'supported'),(False,'structural')):
        assert counts[label]==len({w['factual'] for w in witnesses if w['supported']==gate})
    record=dict(**case,**counts,own=own,priorPolicy=previous['strategy'],priorPositions=previous['positions'],
                currentPositions=trace[index]['positions'],fresh=trace[index]['freshWorlds'],witnesses=witnesses,
                traceHash=sha(d/(side+'.jsonl.gz')),replayHash=sha(d/'replay.json.gz'))
    save(out/(case['panel']+'-'+d.name+'.json'),record)
    return counts


def main(plan_path):
    p=read(plan_path)
    out=ROOT/'results'/p['id']
    out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path,out/'protocol.json')
    source=ROOT/p['parent']/'sources/belief.cpp'
    assert sha(source)==read(source.parent.parent/'build.json')['sources'][source.name]
    subprocess.run(['c++','-O3','-std=c++17','-I',source.parent,HERE/'probe.cpp','-o',out/'probe'],check=True)
    census,cases=select(p)
    save(out/'selection.json',dict(census=census,cases=cases))
    with ThreadPoolExecutor(max_workers=4) as pool:
        values=list(pool.map(lambda c:measure(c,p,out),cases))
    panels={}
    for label,totals in census.items():
        rs=[v for c,v in zip(cases,values) if c['panel']==label]
        panels[label]=dict(**totals,positions=len(rs),totalTargets=sum(r['targets'] for r in rs),
            factualReached=sum(r['reached'] for r in rs),certifiedFactual=sum(r['certified'] for r in rs),
            structuralTargets=sum(r['structural'] for r in rs),supportedTargets=sum(r['supported'] for r in rs),
            structuralCases=sum(r['structural']>=r['targets']*.1 for r in rs),supportedCases=sum(r['supported']>=r['targets']*.1 for r in rs))
    summary=dict(panels=panels,implementation={f.name:sha(f) for f in (plan_path,source,HERE/'probe.cpp',Path(__file__),out/'probe')},
                 passes=all(r['supportedCases']>=5 for r in panels.values()))
    save(out/'summary.json',summary)
    print(json.dumps(panels))


if __name__=='__main__':main(Path(sys.argv[1]))
