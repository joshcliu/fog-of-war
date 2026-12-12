"""Sealed three-arm Sketch5 games with independent private replay checks."""
import argparse,json,os,random,sys,time,subprocess
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor,as_completed
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.short_stretches.fit import read,save,sha
from benchmarks.compute_slot import compute_slot

def qualify(p,out):
    from benchmarks.short_stretches.portable_net import Portable
    from benchmarks.short_stretches.bridge import Bank,certify,select,structural
    import chess
    from referee import FowBoard
    net=Portable(read(ROOT/p['model']))
    # Private interface only. The factual moves/FEN never enter this sampler.
    f=read(ROOT/p['qualificationStream']);side=True
    views=f['observations'];own={int(k):v for k,v in f['ownMoves'].items()};bank=Bank(side,net,590171361)
    snaps=[]
    for i in range(9):
        bank.accept(views[i],own.get(i-1))
        if i%2==0:
            if i==8:bank.anchors[6]=[]  # A forced mechanical test, never a natural-recovery count.
            paths=bank.rebuild(1.)
            assert all(certify(z.moves,side,views[:i+1],own) for z in paths)
            snaps.append({'ply':i,'paths':len(paths),'origins':bank.stats['origins']})
    assert paths and any(int(k)>2 and n for k,n in snaps[-1]['origins'].items()) and len(paths)>=2
    pool=[paths[0].board.fen(en_passant='fen')]
    r,k=select(pool,paths,bank.h,side,32,'rerank',random.Random(23));assert set(r)<=set(pool) and k==0
    z,k=select(pool,paths,bank.h,side,32,'bridge',random.Random(23));assert k>0 and len(z)<=32
    z,k=select([],paths,bank.h,side,32,'bridge',random.Random(23));assert z and k==len(z)
    # Corrupting a past private observation must invalidate a formerly accepted path.
    bad=list(views[:9]);bad[3]='?'*64;assert not certify(paths[0].moves,side,bad,own)
    return dict(passed=True,snapshots=snaps,forcedRecovery=True)

def single(p,index,lane):
    os.sched_setaffinity(0,lane)
    from referee import run_match,FowBoard,observation,outcome,position_key,fow_moves
    from benchmarks.short_stretches.bridge import certify
    g=p['games'][index]; folder=ROOT/p['output']/g['id']; folder.mkdir(exist_ok=False)
    m=read(ROOT/p['manifest']); seed=g['seed']
    def bot(arm,col):
        return [str(ROOT/p['enginePython']),'-B',str(ROOT/'benchmarks/short_stretches/wire.py'),'--arm',arm,'--seed',str(seed+(col=='black')*431),
                '--model',str(ROOT/p['model']),'--stockfish',m['stockfish'],'--metrics',str(folder/(col+'.jsonl'))]
    left=g['a'] if g['color']=='white' else g['b'];right=g['b'] if g['color']=='white' else g['a']
    short=g['stage']=='safety';base,inc=(60,1) if short else (180,2)
    replay=run_match(bot(left,'white'),bot(right,'black'),base=base,increment=inc,white_name=left,black_name=right,max_plies=800)
    save(folder/'replay.json',replay);frames=replay['frames'];b=FowBoard();counts=Counter({position_key(b):1})
    assert not replay.get('failedSide') and replay['result'] in ('1-0','0-1','1/2-1/2'),(replay['reason'],replay.get('privateDiagnostics',{}))
    for i,f in enumerate(frames):
        if i:
            assert f['move'] in {z.uci() for z in fow_moves(b)};b.push_uci(f['move']);counts[position_key(b)]+=1
        assert f['white']==observation(b,True) and f['black']==observation(b,False)
        end=outcome(b,counts)
        if i<len(frames)-1:assert end is None
    assert end and (replay['result'],replay['reason'])==end
    stat={}
    for color,arm in [('white',left),('black',right)]:
        white=color=='white';stats=Counter()
        rows=[json.loads(l) for l in (folder/(color+'.jsonl')).read_text().splitlines()]
        views=[f[color] for f in frames];own={i:frames[i+1]['move'] for i in range(len(frames)-1) if (i%2==0)==white}
        assert len(rows)==len(own)
        for row in rows:
            i=row['ply'];assert own[i]==row['move'] and row['clock']>0
            assert abs(row['clock']-frames[i]['clocks'][int(not white)])<.025 and row['elapsed']<=row['clock']+.01
            if row.get('certificate'):
                assert arm=='bridge' and len(row['certificate'])==i and certify(row['certificate'],white,views[:i+1],own)
            if arm=='rerank':assert not row['newRoots']
            if arm!='plain':assert row['selected']<=32 and row['bank']['paths']<=40
            stats.update(decisions=1,searched=int(row['searchUsed']),witness=int(row.get('bank',{}).get('paths',0)>0),
                         newRootSearch=int(bool(row['newRoots'] and row['searchUsed'])),trueEmpty=int(row['nativeSize']==0),recoveredSearch=int(not row['nativeSize'] and row['newRoots'] and row['searchUsed']),emergency=int(row.get('emergency',False)))
        stat[arm]=dict(stats)
    points=.5 if replay['result']=='1/2-1/2' else float((replay['result']=='1-0')==(g['color']=='white'))
    result=dict(**g,score=points,plies=len(frames)-1,success=True,trace=stat,reason=replay['reason'])
    save(folder/'audit.json',result);return result

def main(p,path):
    from benchmarks.continual_search.resources import hardware
    assert p['id'].startswith('sketch5-short-stretch-games-')
    with compute_slot(p['id']):
        out=ROOT/p['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',p)
        for n,h in {**p['hashes'],**p['remoteHashes']}.items():assert sha(ROOT/n)==h,n
        gate=read(ROOT/p['fitGate']);assert gate['passed'] and gate['model']==sha(ROOT/p['model'])
        manifest=read(ROOT/p['manifest']);pins=manifest['expectedFilesSha256']
        # Check the runtime itself, not only the manifest. Include imported Python sources, Stockfish and native extension.
        verified={}
        for n,h in pins.items():
            if n.endswith('.so') or '/source/src/fow_chess/' in n or (ROOT/n)==Path(manifest['stockfish']):
                assert sha(ROOT/n)==h,n;verified[n]=h
        assert any(k.endswith('.so') for k in verified) and str(Path(manifest['stockfish']).relative_to(ROOT)) in verified
        save(out/'runtime-pins.json',verified)
        save(out/'qualification.json',qualify(p,out))
        hw=hardware(p['resources'],p['resources']['maximumWorkers']);save(out/'hardware.json',hw);lanes=hw['lanes']
        results=[]; errors=[]
        def run(i,lane):
            spec=p['games'][i]
            proc=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'--plan',str(path),'--game',str(i),'--lane',','.join(map(str,lane))],
                cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=2400)
            dest=out/(spec['id']+'.log');dest.write_text(proc.stdout[-16000:])
            if proc.returncode:raise RuntimeError(spec['id']+': '+proc.stdout[-800:])
            return read(out/spec['id']/'audit.json')
        from queue import Queue
        queue=Queue()
        for lane in lanes:queue.put(lane)
        def task(i):
            l=queue.get()
            try:return run(i,l)
            finally:queue.put(l)
        for stage in ('safety','screen'):
            indices=[i for i,g in enumerate(p['games']) if g['stage']==stage]
            save(out/'progress.json',dict(status='running '+stage,completed=len(results),failures=errors))
            with ThreadPoolExecutor(min(len(lanes),len(indices))) as pool:
                jobs={pool.submit(task,i):i for i in indices}
                for future in as_completed(jobs):
                    try:results.append(future.result())
                    except Exception as e:errors.append(dict(game=p['games'][jobs[future]]['id'],error=str(e)))
                    pts=defaultdict(list)
                    for r in results:
                        if r['stage']=='screen':pts[r['a']+'/'+r['b']].append(r['score'])
                    save(out/'progress.json',dict(status=stage,completed=len(results),failures=errors,points={k:[sum(v),len(v)] for k,v in pts.items()}))
            if errors:save(out/'gate.json',dict(passed=False,stage=stage,errors=errors,cleanGames=len(results)));return
        cells=defaultdict(list)
        for r in results:
            if r['stage']=='screen':cells[r['a']+'/'+r['b']].append(r)
        assert len(cells)==3 and all(len(v)==24 for v in cells.values())
        scores={k:sum(r['score'] for r in v) for k,v in cells.items()}
        active=sum(r['trace'].get('bridge',{}).get('newRootSearch',0)>0 for v in cells.values() for r in v)
        save(out/'gate.json',dict(passed=scores['bridge/plain']>=15 and scores['bridge/rerank']>=15 and active>=4,scores=scores,activeGames=active,results=results))
        save(out/'progress.json',dict(status='completed',scores=scores,activeGames=active,failures=errors))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);parser.add_argument('--game',type=int);parser.add_argument('--lane')
    args=parser.parse_args();plan=read(args.plan)
    if args.game is None:main(plan,args.plan)
    else:single(plan,args.game,[int(x) for x in args.lane.split(',')])
