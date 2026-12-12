"""Seal four equal-work decisions on each private transcript before reading outcomes."""
from pathlib import Path
import argparse
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.checkpoint_routing.paired_reply import setup,restore,solve as original
from benchmarks.exchange_branches.search import solve


def register():
    design = read(Path(__file__).with_name('design.json'))
    base = read(ROOT/design['base'])
    plan = {k:base[k] for k in ('parent','resources','inputs','source','python','nativePython','iterations',
                                 'expansionCap','branchWallSeconds','hashes','remoteHashes')}
    plan.update(design,output='results/'+design['id'])
    for name in ('benchmarks/king_support/proposal.py','benchmarks/conditional_king/policy.py',
                 'benchmarks/private_danger/histogram.py',design['base']):
        plan['hashes'][name] = sha(ROOT/name)
    for f in Path(__file__).parent.iterdir():
        if f.suffix in ('.json','.py'):
            plan['hashes'][str(f.relative_to(ROOT))] = sha(f)
    path = ROOT/'benchmarks/plans'/(plan['id']+'.json')
    if path.exists():
        assert read(path)==plan
    else:
        save(path,plan)


def decide(p,index,local):
    fish = setup(ROOT/p['parent'],local)
    from referee import FowBoard, observation, fow_moves
    from benchmarks.exchange_branches.proposal import profiles,stratify
    req = read(ROOT/p['inputs'][index])
    pair = req['actions']
    history = req['private']
    side = history['side']=='white'
    seed = p['seed']+100*index
    start = time.perf_counter()
    belief,legal = restore(history,seed)
    n = belief.size()
    row = dict(index=index,origin=req['origin'],actions=pair,worlds=n,picks=dict.fromkeys(('U','S','E','SE'),0),cells={})
    if not n or len(set(pair))!=2 or not set(pair)<=legal:
        return dict(row,abstain='empty or inconsistent private support')
    k = min(n,32)
    def draw(count,offset):
        indices = range(n) if count==n else random.Random(seed+offset).sample(range(n),count)
        return sorted(belief.get_by_index(list(indices)))
    uniform = draw(k,1)
    discovery = draw(min(n,256),2)
    census = discovery if n<=256 else draw(256,3)
    fens = sorted(set(uniform+discovery+census))
    assert len(set(discovery))==len(discovery) and len(set(census))==len(census)
    for fen in fens:
        b = FowBoard(fen)
        if b.turn!=side or observation(b,side)!=history['observations'][-1] or {m.uci() for m in fow_moves(b)}!=legal:
            return dict(row,abstain='inconsistent proposal world')
    info = profiles(fens,pair)
    weighted,groups = stratify(discovery,census,info,k,n<=256,random.Random(seed+4))
    ordinary = [(fen,1.) for fen in uniform]
    row.update(groups=groups,proposalSecondsIncludingRestore=time.perf_counter()-start,
               samples=dict(uniform=ordinary,stratified=weighted),
               firstIsCapture=[FowBoard(uniform[0]).is_capture(__import__('chess').Move.from_uci(a)) for a in pair])
    for arm,sample in [('U',ordinary),('S',weighted),('E',ordinary),('SE',weighted)]:
        roots,weights = zip(*sample,strict=True)
        cell = solve(roots,weights,info,side,pair,seed+5,p,fish,arm in ('E','SE'))
        row['cells'][arm] = cell
        row['picks'][arm] = cell['pick']
    if index==0:
        raw = original(uniform,side,pair,seed+5,p,fish,'raw')
        repeat = original(uniform,side,pair,seed+5,p,fish,'ordinary')
        for key in ('checksum','means','nodes','best','pick'):
            assert row['cells']['U'][key]==raw[key]==repeat[key],key
        row['anchorExact'] = True
    return row


def stage(p,path):
    from benchmarks.correction_returns.study import execution,hardware,verify
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    from benchmarks.sketch5_parallel import save as update
    out = ROOT/p['output']
    with compute_slot(p['id']) as fd:
        out.mkdir(exist_ok=False)
        save(out/'protocol.json',p)
        try:
            pins = {**p['hashes'],**p['remoteHashes']}
            verify(pins)
            save(out/'pins.json',pins)
            hw = hardware(p)
            save(out/'hardware.json',hw)
            execution.LANES = hw['lanes']
            def run(i,lane):
                folder = out/f'case-{i:03d}'
                folder.mkdir()
                cmd = [ROOT/p['nativePython'],'-B',Path(__file__),'--plan',path,'--index',str(i)]
                record = execution.run_logged(cmd,folder/'execution',lane,timeout=p['branchWallSeconds'],slot_fd=fd)
                return dict(index=i,ok=record['returncode']==0)
            done = []
            def publish(row):
                done.append(row)
                update(out/'progress.json',dict(finished=len(done),failed=sum(not r['ok'] for r in done)))
            pilot = run(0,0)
            publish(pilot)
            assert pilot['ok'] and read(out/'case-000/choice.json').get('anchorExact')
            jobs = list(range(1,len(p['inputs'])))
            rows = schedule(jobs,hw['lanes'],run,publish)
            assert len(rows)==len(jobs) and all(r['ok'] for r in rows)
            verify(pins)
            save(out/'choices-sealed.json',{str(i):sha(out/f'case-{i:03d}/choice.json') for i in range(len(p['inputs']))})
            update(out/'progress.json',dict(stage='completed',positions=len(done),failures=0))
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)))
            raise


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--register',action='store_true')
    cli.add_argument('--plan',type=Path)
    cli.add_argument('--local',action='store_true')
    cli.add_argument('--index',type=int)
    args=cli.parse_args()
    if args.register:
        with compute_slot('register exchange-branch comparison'):
            register()
    else:
        p=read(args.plan)
        if args.local:
            with compute_slot('exchange-branch native engineering check'):
                r=decide(p,args.index,True)
                assert r.get('anchorExact')
                save(ROOT/('results/local-'+p['id']+'/anchor.json'),r)
        elif args.index is None:
            stage(p,args.plan.resolve())
        else:
            save(ROOT/p['output']/f'case-{args.index:03d}/choice.json',decide(p,args.index,False))
