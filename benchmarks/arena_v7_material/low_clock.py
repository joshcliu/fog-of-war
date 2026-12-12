"""Finish only the previously unplayed low-bank origin with the v7 production supervisor."""
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import json
import os
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.arena_v7_material import forks as study
from benchmarks.arena_v7_material.register_forks import PLAN as ORIGINAL, read, seal, digest
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import make_controller, replace

forks=study.forks; shared=study.shared; live=study.live
NAME='sketch5-v7-material-low-clock-2026-11-22-v1'
PLAN=ROOT/'benchmarks/plans'/(NAME+'.json')
TARGET='t8pocawm'


def register():
    p=read(ORIGINAL);previous=p['output']
    p['id']=NAME;p['output']='results/'+NAME;p['originalOutput']=previous
    p['hashes'][str(Path(__file__).resolve().relative_to(ROOT))]=digest(Path(__file__).resolve())
    p['remoteHashes'][str(ORIGINAL.relative_to(ROOT))]=digest(ORIGINAL)
    for file in ('brain','build.json','forks/'+TARGET+'/worker/execution.json'):
        p['remoteHashes'][previous+'/'+file]=digest(ROOT/previous/file)
    p['completion']='Only t8pocawm, previously stopped before selection or any branch. Reconstruct with original queue/backlog/standby deadlines. Override only the past own action feedback and restore archived clocks. Keep the same unsafe-move criterion. Abstain if focal search cannot deliver in time. Share a single future for an identical action, including the live pending queue. If a changed pair cannot make an exact two-seat snapshot, report unmeasured. Never restart a finished comparison.'
    p['seed']=2844200000;p['future']=2844300000;p['resources']['maximumWorkers']=1
    seal(PLAN,p)


def setup(p):
    frozen=ROOT/p['frozenExperiment']
    os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(frozen/'model'),
                      FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),
                      FOW_PRIOR_PYTHON=str(ROOT/p['modelPython']),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')


def replay(p,c,scope,rounds,exe,dest):
    # Search still chooses naturally. The next private packet must carry the
    # action the public referee actually accepted, even with work in flight.
    src=replace(Path(player.__file__).read_text(),"actual='-' if prefix or not standby else choice",
                "actual='-' if prefix or not standby else (args.archived or choice)")
    controller=make_controller(src)
    game=live.Game()
    seats=[]
    for i,col in enumerate(('w','b')):
        args=SimpleNamespace(brain=str(exe),engine=str(ROOT/p['stockfish']),seed=c['seed']+1000000*i,
                             rounds=rounds,role='candidate',laboratory=False,archived=None)
        seat=live.Seat(controller,args,col)
        scope.callback(seat.close);seats.append(seat)
    logs=[]
    for i,frame in enumerate(c['prefix']):
        who=game.seat
        assert frame==game.frames[-1] and live.end(game) is None
        final=i==c['ply']
        past=c['native'] if final else c['prefix'][i+1]['move']
        clocks=c['postDecisionClocks'] if final else c['prefix'][i+1]['clocks']
        seat=seats[who]
        seat.args.archived=past
        for s,side in enumerate(('white','black')):
            game.pending[s].append(frame[side])
        views=game.pending[who];bank=frame['clocks'][who]
        game.wire_input[who].extend([*views,str(bank)]);game.pending[who]=[]
        row=seat.move(views,bank)
        seat.args.archived=None
        legal={m.uci() for m in live.referee.fow_moves(game.board)}
        assert row['move'] in legal and past in legal
        if seat.context:assert seat.context[1]==past
        log={k:row.get(k) for k in ('choice','positions','iterations','rootWorlds','carriedWorlds','strategy','decisionSource','move','backlog')}
        logs.append(log)
        with (dest/'prefix.jsonl').open('a') as f:print(json.dumps(dict(ply=i,seat=who,recorded=past,**log)),file=f)
        assert clocks[1-who]==frame['clocks'][1-who] and 0<=clocks[who]-2<=bank+.00001
        game.clocks[who]=clocks[who]-2
        if not final:assert live.commit(game,{'move':past}) is None
    return game,seats,logs


def worker(p,c,out):
    setup(p);base=ROOT/p['originalOutput'];exe=base/'brain'
    cases=read(ROOT/p['roster'])['cases']
    pilot=min(cases,key=lambda r:r['ply'])
    with ExitStack() as scope:
        _,_,expected=study.reconstruct(p,pilot,ROOT/p['frozenExperiment']/'brain',8,scope)
    (out/'qualification').mkdir()
    with ExitStack() as scope:
        _,_,rebuilt=replay(p,pilot,scope,8,exe,out/'qualification')
        assert [{k:r[k] for k in e} for r,e in zip(rebuilt,expected,strict=True)]==expected
    with ExitStack() as scope:
        g,seats,logs=replay(p,c,scope,0,exe,out)
        focal=seats[g.seat]
        start=time.monotonic();roots=[];utilities={}
        if focal.context and logs[-1]['decisionSource']=='search' and logs[-1]['rootWorlds']:
            roots=forks.lab(focal.workers[0],'LABMATERIALROOTS')['roots']
            assert len(roots)==logs[-1]['rootWorlds']
            utilities=forks.lab(focal.workers[0],'LABMATERIALVALUES')
        choice=study.select(roots,utilities,c['native'],c['side'],c['prefix'][-1][c['side']])
        choice.update(rootCount=len(roots),elapsed=time.monotonic()-start,rebuilt=logs[-1]['move'])
        shared.save(out/'choice.json',dict(id=TARGET,native=c['native'],roots=roots,utilities=utilities,**choice))
        moves=dict(original=c['native'],safer=choice['move']);scores={};arms={}
        changed=moves['original']!=moves['safer']
        if changed:
            assert all(s.context for s in seats),'changed action requires two quiescent seats'
            for label in ('safer','original'):
                rec=forks.continuation(g,seats,c,moves[label],c['future'],out,label,False)
                arms[label]=rec
                scores[label],_=study.check_game(c,out/(label+'.json.gz'),moves[label],rec['outcome'])
            a,b=arms.values();assert a['probes']==b['probes'] and a['postDecisionClocks']==b['postDecisionClocks']
            assert all(x['seq']==y['seq'] and x['workers']==y['workers'] for x,y in zip(a['snapshot'],b['snapshot'],strict=True))
        else:
            assert live.commit(g,{'move':c['native']}) is None
            result=live.play(g,seats)
            live.log_game(out,'original',g,result)
            scores['original'],_=study.check_game(c,out/'original.json.gz',c['native'],result)
            scores['safer']=scores['original'];arms['original']=dict(outcome=result)
        receipt=dict(id=TARGET,side=c['side'],ply=c['ply'],original=c['native'],safer=choice['move'],reason=choice['reason'],
                     selectorSeconds=choice['elapsed'],rebuilt=choice['rebuilt'],scores=scores,
                     failures={k:v['outcome']['failedSide'] for k,v in arms.items() if v['outcome'].get('failedSide')},played=len(arms))
        shared.save(out/'branches.json',dict(seed=c['future'] if changed else None,moves=moves,arms=arms,sharedContinuation=not changed))
        shared.save(out/'receipt.json',receipt)


def run(p,out):
    assert forks.state()==1
    for k,h in (p['hashes']|p['remoteHashes']).items():assert digest(ROOT/k)==h,k
    old=ROOT/p['originalOutput']
    failure=read(old/'failure.json')
    assert failure['stage']=='forks' and sum(not r['ok'] for r in failure['closed'])==1
    assert len(list((old/'forks').glob('*/receipt.json')))==36 and not (old/'forks'/TARGET/'choice.json').exists()
    out.mkdir(exist_ok=False);shutil.copyfile(PLAN,out/'protocol.json')
    alloc=shared.hardware(p['resources'],1);shared.save(out/'allocation.json',alloc)
    shared.bounded.LANES=alloc['lanes']
    proc=shared.bounded.run_logged([sys.executable,'-Bu',__file__,'--one'],out/'worker',0,timeout=1800)
    if proc['returncode']:raise RuntimeError((out/'worker/stderr.txt').read_text()[-1300:])
    rows=[read(f) for f in (old/'forks').glob('*/receipt.json')]
    shared.save(out/'combined.json',study.summary(rows+[read(out/'receipt.json')]))


if __name__=='__main__':
    if sys.argv[1:]==['--register']:register()
    else:
        plan=read(PLAN);out=ROOT/plan['output']
        if sys.argv[1:]==['--one']:
            case=next(c for c in read(ROOT/plan['roster'])['cases'] if c['id']==TARGET)
            worker(plan,dict(case,seed=plan['seed'],future=plan['future']),out)
        else:
            with forks.compute_slot(NAME):run(plan,out)
