"""Inventory both colors, compile reachable branches, then compare v7 from move one."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import gzip
import json
import os
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.greek_gift_model.both_color_book import ConnectedBook
from benchmarks.public_policy.private_stream import Stream
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v7_opening_clocks import branch_playing as play
from benchmarks.v6_live_forks.controller import replace
from benchmarks.compute_slot import compute_slot

DESIGN = Path(__file__).with_name('both_color_book_protocol.json')
read,save,hash_file = play.base.read,play.base.save,play.base.hash_file
PLAN = read(DESIGN)
OUT = ROOT/'results'/PLAN['id']
DATA = ROOT/'data/public-top30-greek-gift-month-2026-11-21-v1'
FROZEN = ROOT/'results/local-v7-prepared-replies-2026-11-22-v1'
INFERENCE = ROOT/'results/local-v7-branch-preparation-2026-11-22-v1/inference'
SIDES = ('white','black')
OPPONENTS = ('v7','adaptive','capture')


def contexts(game,side):
    history = OpeningBook({},side,0)
    frames = game['frames']
    parent = None
    for ply in range(int(side=='black'),min(len(frames)-1,16),2):
        views = [f[side] for f in frames[max(0,ply-1):ply+1]]
        key = history.observe(views)
        action = frames[ply+1]['move']
        yield history.turn,key,views,action,parent
        history.commit(action)
        parent=(key,action)


def fit():
    manifest=DATA/'manifest.json'
    assert hash_file(manifest)==PLAN['archiveManifest']
    inputs={r['id']:r for r in read(manifest)['games']}
    census={}; dev=[]; fits=Counter(); trajectories=set()
    for meta in read(DATA/'selection.json'):
        side='white' if meta['white']=='Greek Gift' else 'black'
        version=meta[side+'Version']
        if version==33:continue
        entry=inputs[meta['id']];raw=(ROOT/entry['path']).read_bytes()
        assert sha256(raw).hexdigest()==entry['sha256']
        g=json.loads(raw)
        assert g['id']==meta['id'] and g[side]=='Greek Gift' and g[side+'Version']==version
        if version==30:
            dev.append((entry,side));continue
        assert version in (25,27,28,29)
        fits[side]+=1
        team=g['blackPlayerId' if side=='white' else 'whitePlayerId']
        trajectories.add(tuple(f['move'] for f in g['frames'][1:]))
        era='old' if version==25 else 'recent'
        for turn,key,views,action,parent in contexts(g,side):
            node=census.setdefault(key,dict(side=side,turn=turn,parent=parent,
                old=defaultdict(Counter),recent=defaultdict(Counter),example=g['id']))
            assert node['parent']==parent and node['side']==side
            node[era][action][team]+=1
    table={};counts=defaultdict(Counter)
    for key,node in sorted(census.items(),key=lambda item:item[1]['turn']):
        tally=counts[(node['side'],node['turn'])]
        tally['observed']+=1
        if node['parent']:
            ancestor,move=node['parent']
            if ancestor not in table or move not in table[ancestor]['moves']:continue
        for era in ('recent','old'):
            votes=node[era]
            total=sum(sum(v.values()) for v in votes.values())
            if total<5:continue
            kept={m:sum(c.values()) for m,c in votes.items() if
                  len(c)>=2 and sum(c.values())>=3 and 10*sum(c.values())>=total}
            if kept:
                table[key]=dict(side=node['side'],turn=node['turn'],moves=kept,era=era,
                    observations=total,example=node['example'],parent=node['parent'])
                tally['usable']+=1
                break
    save(OUT/'census.json',census)
    save(OUT/'book.json',table)
    validation=defaultdict(Counter);case_results=[];overlap=0
    for entry,side in dev:
        g=read(ROOT/entry['path']); duplicate=tuple(f['move'] for f in g['frames'][1:]) in trajectories
        overlap+=duplicate
        prefix=Stream(side);seen=[]; active=True
        for turn,key,views,action,_ in contexts(g,side):
            for view in views:feat=prefix.observe(view,180.)
            prefix.record(action)
            row=validation[(side,turn)];row['all']+=1
            target=table.get(key)
            if not target:active=False
            if active:
                assert set(target['moves'])<=set(feat['legal'])
                row['covered']+=1
                row['actualInBook']+=action in target['moves']
                leader=min(target['moves'],key=lambda m:(-target['moves'][m],m))
                row['modalAgrees']+=action==leader
            seen.append(dict(turn=turn,key=key,covered=active,action=action))
        case_results.append(dict(id=g['id'],side=side,duplicatedCompleteTrajectory=duplicate,rows=seen))
    save(OUT/'version30.json',case_results)
    def unfold(data):
        return {s:{str(t):data[s,t] for t in range(1,9)} for s in SIDES}
    eligible=all(sum(validation[s,t]['covered'] for t in range(1,5))>=
                 .5*sum(validation[s,t]['all'] for t in range(1,5)) and validation[s,2]['covered'] for s in SIDES)
    result=dict(training=fits,developmentGames=len(dev),completeTrajectoryOverlap=overlap,
        keys=len(census),reachable=len(table),counts=unfold(counts),development=unfold(validation),eligible=bool(eligible))
    save(OUT/'coverage.json',result)
    return table,result


def setup():
    baseline=read(FROZEN/'build.json')
    release=read(ROOT/'submission/selected/current.json')
    assert release['arenaVersion']==7 and hash_file(ROOT/release['archive'])==baseline['archive']==PLAN['release']
    assert hash_file(FROZEN/'pristine')==baseline['pristine'] and hash_file(play.base.ENGINE)==baseline['stockfish']
    assert all(hash_file(play.base.MODEL/f)==h for f,h in baseline['models'].items())
    original=Path(play.base.player.__file__).read_text()
    with ZipFile(ROOT/release['archive']) as z:
        assert z.read('player.py')==original.encode()
        for name in z.namelist():
            if name.startswith('benchmarks/') and name.endswith('.py'):
                assert (INFERENCE/name).read_bytes()==z.read(name)
    setup_code="""    book=None
    if os.environ.get('FOGITOS_GREEK_CONNECTED_BOOK')=='on':
        from benchmarks.greek_gift_model.both_color_book import ConnectedBook
        table=json.loads(Path(__file__).with_name('book.json').read_bytes())
        book=ConnectedBook(table,'white' if side=='w' else 'black',args.seed+511)
"""
    code=replace(original,'    queued=deque();',setup_code+'    queued=deque();')
    marker="            actual='-' if prefix"
    code=replace(code,marker,"""            if book is not None and seq<=8 and not prefix:
                choice, metadata=book.propose(views,choice,source)
                info.update(metadata)
"""+marker)
    compile(code,'book-player.py','exec');(OUT/'book-player.py').write_text(code)
    os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(play.base.MODEL),
        FOW_PRIOR_PYTHON=sys.executable,FOW_PRIOR_SCRIPT=str(INFERENCE/'benchmarks/v6_tactical_sampler/server.py'),
        OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',PYTHONPATH=str(ROOT))
    adaptive=read(play.ADAPTIVE/'snapshot.json')['files']
    for f in ('reference/assets/stockfish14','reference/assets/obscuro'):
        assert hash_file(play.ADAPTIVE/f)==adaptive[f]
    save(OUT/'provenance.json',dict(neural=baseline['models'],release=release['sha256'],brain=baseline['pristine'],
        stockfish=baseline['stockfish'],adaptive=adaptive['reference/assets/obscuro'],
        files={str(f.relative_to(ROOT)):hash_file(f) for f in (DESIGN,Path(__file__),Path(__file__).with_name('both_color_book.py'),
              OUT/'book-player.py',OUT/'book.json',Path(play.prior.referee.__file__),ROOT/'vendor/mit-starter/baseline.py',
              Path(sys.modules[OpeningBook.__module__].__file__),Path(sys.modules[Stream.__module__].__file__))}))


def command(name,seed,log,rounds=None):
    if name in ('adaptive','capture'):
        return play.actor(name,seed,log)
    wrapper=Path(play.base.player.__file__) if name=='v7' else OUT/'book-player.py'
    cmd=['env','FOGITOS_GREEK_CONNECTED_BOOK='+('on' if name=='book' else 'off'),sys.executable,str(wrapper),
         '--brain',str(FROZEN/'pristine'),'--role','candidate','--seed',str(seed),'--engine',str(play.base.ENGINE),'--metrics',str(log)]
    return cmd+(['--rounds',str(rounds)] if rounds else [])


def smoke(table):
    # Reconstruct the opponent's actual first move locally; only own views cross the wire.
    import referee
    results=[]
    for side in SIDES:
        controls=[]
        for arm in ('v7','off','book'):
            seed=PLAN['firstSeed']-100
            log=OUT/f'smoke-{side}-{arm}.jsonl'
            b=referee.FowBoard(); player=referee.Bot(command(arm,seed,log,24),side=='white',180,2)
            mirror=ConnectedBook(table,side,seed+511);pending=[]
            try:
                while len(b.move_stack)<(3 if side=='white' else 4):
                    view=referee.observation(b,side=='white');pending.append(view);player.observe(view,len(b.move_stack))
                    if b.turn==(side=='white'):
                        action,_=player.move(180.)
                        assert action in {m.uci() for m in referee.fow_moves(b)}
                        if arm=='book':
                            # The worker's native move is available in its final receipts below.
                            controls.append((list(pending),action))
                        pending=[]
                    else:
                        action=next(m.uci() for m in sorted(referee.fow_moves(b),key=lambda m:m.uci()))
                    b.push_uci(action)
                until=time.monotonic()+2
                while time.monotonic()<until and (not log.exists() or len(log.read_text().splitlines())<2):
                    time.sleep(.005)
            finally:player.close()
            rows=[json.loads(line) for line in log.read_text().splitlines()]
            assert len(rows)==2
            if arm=='v7':reference=rows
            if arm=='off':
                for a,b in zip(reference,rows,strict=True):
                    assert all(a[k]==b[k] for k in ('move','strategy','expansions','iterations','positions','rootWorlds'))
            if arm=='book':
                for (views,action),row in zip(controls,rows,strict=True):
                    picked,info=mirror.propose(views,row['bookNative'],row['decisionSource'])
                    assert picked==action and info['bookKey']==row['bookKey']
                results.append(dict(side=side,moves=[r['move'] for r in rows],native=[r['bookNative'] for r in rows]))
    save(OUT/'qualification.json',results)


def match(task,table):
    stage,opponent,color,seed,arm=task
    dest=OUT/stage/f'{opponent}-{color}-{seed}-{arm}';dest.mkdir(parents=True)
    args=[command(arm,seed,dest/'focal.jsonl'),command(opponent,seed+1000000,dest/'opponent.jsonl')]
    names=[arm,opponent]
    if color=='black':args.reverse();names.reverse()
    save(dest/'commands.json',args)
    game=play.prior.referee.run_match(*args,base=180,increment=2,max_plies=800,white_name=names[0],
                                     black_name=names[1],match_id=dest.name)
    with gzip.open(dest/'replay.json.gz','xt') as f:json.dump(game,f)
    audit_frames(game,800)
    turns=play.prior.clocks(game,color);play.prior.clocks(game,SIDES[1-SIDES.index(color)])
    log=dest/'focal.jsonl'
    trace=[json.loads(line) for line in log.read_text().splitlines()] if log.is_file() else []
    if not game.get('failedSide'):
        assert len(turns)==len(trace) or (len(turns)==len(trace)+1 and len(trace)>=8)
    for after,row in zip(turns,trace):
        assert after['move']==row['move'] and abs(after['bank']-row['bank'])<.0001
    actions=[]
    if arm=='book':
        mirror=ConnectedBook(table,color,seed+511)
        for (turn,key,views,actual,_),row in zip(contexts(game,color),trace):
            picked,info=mirror.propose(views,row['bookNative'],row['decisionSource'])
            assert picked==actual and key==row['bookKey']==info['bookKey'] and info['bookReason']==row['bookReason']
            actions.append(dict(turn=turn,key=key,move=actual,native=row['bookNative'],reason=row['bookReason']))
    result=game['result']
    points=.5 if result=='1/2-1/2' else float(result==('1-0' if color=='white' else '0-1'))
    closed=dict(id=dest.name,arm=arm,opponent=opponent,side=color,seed=seed,points=points,plies=len(game['frames'])-1,
                forfeit=game.get('failedSide'),reason=game['reason'],actions=actions)
    save(dest/'audit.json',closed)
    return closed


def stage(name,tasks,table):
    random.Random(PLAN['firstSeed']+len(tasks)).shuffle(tasks)
    save(OUT/(name+'-roster.json'),tasks)
    rows=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending=iter(tasks)
        live={pool.submit(match,next(pending),table) for _ in range(min(4,len(tasks)))}
        while live:
            done=next(as_completed(live));live.remove(done)
            r=done.result();rows.append(r)
            with (OUT/(name+'-closed.jsonl')).open('a') as f:print(json.dumps(r),file=f)
            if r['forfeit']:raise RuntimeError('Forfeit recorded: '+r['id'])
            task=next(pending,None)
            if task:live.add(pool.submit(match,task,table))
    return rows


def main():
    with compute_slot(PLAN['id']):
        OUT.mkdir(exist_ok=False);save(OUT/'protocol.json',PLAN)
        table,report=fit()
        if not report['eligible']:
            save(OUT/'result.json',dict(status='coverage gate failed'));return
        setup();smoke(table)
        tasks=[('pilot',o,s,PLAN['firstSeed']+100*i+j,a) for i,o in enumerate(OPPONENTS)
               for j in range(2) for s in SIDES for a in ('book','off')]
        rows=stage('pilot',tasks,table)
        totals=defaultdict(Counter);colors=defaultdict(Counter);changes=Counter();pairs=Counter()
        for r in rows:
            totals[r['opponent']][r['arm']]+=r['points'];colors[r['side']][r['arm']]+=r['points']
            if any(x['move']!=x['native'] and x['turn']>1 for x in r['actions']):changes[r['side']]+=1
        for r in rows:
            if r['arm']=='book':
                control=next(c for c in rows if c['arm']=='off' and (c['seed'],c['side'],c['opponent'])==(r['seed'],r['side'],r['opponent']))
                pairs[str(r['points']-control['points'])]+=1
        book=sum(t['book'] for t in totals.values());off=sum(t['off'] for t in totals.values())
        passed=(book>=8 and book-off>=1 and all(totals[o]['book']>=totals[o]['off'] for o in ('v7','adaptive'))
                and all(changes[s]>0 for s in SIDES))
        result=dict(games=len(rows),book=book,ordinary=off,byOpponent=totals,byColor=colors,
                    pairs=pairs,postOpenerChangeGames=changes,forfeits=sum(bool(r['forfeit']) for r in rows),qualified=passed)
        save(OUT/'pilot.json',result);print(json.dumps(result),flush=True)
        if passed:
            tasks=[('screen','v7',s,PLAN['confirmationSeed']+j,'book') for j in range(12) for s in SIDES]
            fresh=stage('screen',tasks,table);score=sum(r['points'] for r in fresh)
            result['screen']=dict(points=score,games=len(fresh),advanced=score>=15)
        save(OUT/'result.json',result)


if __name__=='__main__':
    try:main()
    except Exception as exc:
        if OUT.is_dir() and not isinstance(exc,FileExistsError) and not (OUT/'failure.json').exists():
            save(OUT/'failure.json',dict(error=repr(exc)))
        raise
