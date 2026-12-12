"""Join the private proposals to game evidence after every Linux decision is sealed."""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median,mean
import json
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import referee
from benchmarks.rc1_quiet_tactics.review import material,secured,played,actor_won
from benchmarks.rc1_quiet_tactics.study import read,read_game,sha,save
from benchmarks.rc1_secured_capture.prepare import private_cases

def evaluate(g,c,s):
    frames=g['frames'];seat=int(c['side']=='black');t=len(c['packets']);ply=2*(t-1)+seat
    board=referee.FowBoard();visits=Counter({referee.position_key(board):1})
    for f in frames[1:ply+1]:
        board.push_uci(f['move']);visits[referee.position_key(board)]+=1
    actor=board.turn;start=material(board,actor)
    legal=referee.fow_moves(board);immediate={};unsafe={};menu={}
    for a in legal:
        with played(board,visits,a):
            end=referee.outcome(board,visits);gain=material(board,actor)-start
        if gain>=3:menu[a.uci()]=gain
        immediate[a.uci()]=bool(end and actor_won(end,actor))
        unsafe[a.uci()]=bool(end and actor_won(end,not actor))
        if gain>=3:immediate[a.uci()]=secured(board,visits,a,actor,start)
    assert sorted(menu)==sorted(c['menu'])
    assert all(menu[k]==v[0] for k,v in s['menu'].items())
    moves=dict(native=s['native'],challenger=s['chosen'],expert=frames[ply+1]['move'])
    m={k:dict(move=a,secure=immediate[a],unsafe=unsafe[a]) for k,a in moves.items()}
    return dict(moves=m,soundMenu=[k for k in menu if immediate[k]],physicallyWinning=[a for a in immediate if immediate[a]],
                nativeTrace=s['prefix'][-1],sample=s['sample'],private=s['menu'],seconds=s['seconds'])

def main(out):
    p=read(out/'protocol.json');assert p==read(ROOT/'benchmarks/plans'/(out.name+'.json'))
    for f,digest in p['localSourceDigests'].items():assert sha(ROOT/f)==digest,(f,digest)
    assert all(sha(ROOT/f)==digest for f,digest in p['hashes'].items())
    assert sha(ROOT/p['package'])==p['remoteHashes'][p['package']]
    import zipfile,hashlib
    with zipfile.ZipFile(ROOT/p['package']) as z:
        assert hashlib.sha256(z.read('bin/stockfish14')).hexdigest()==p['remoteHashes'][p['engine']]
    sealed=read(out/'sealed.json');assert sha(out/'receipts.jsonl')==sealed['receipts']
    receipts=[json.loads(x) for x in (out/'receipts.jsonl').read_text().splitlines()]
    assert len(receipts)==sealed['cases']==len({v['id'] for v in receipts}) and all(x['ok'] for x in receipts)
    receipts={r['id']:r for r in receipts};cases=read(ROOT/p['packets']);meta=read(ROOT/p['labelsSource'])
    base=read(ROOT/p['base']);old=read(ROOT/base['packets']);assert cases[:len(old)]==old
    assert len({m['opening'] for m in meta})==len(cases)==len(receipts)
    lanes=read(out/'allocation.json')['lanes'];assert len(set(sum(lanes,[])))==len(lanes)*4
    stats=defaultdict(Counter);details=[];timings=[]
    for case,m in zip(cases,meta,strict=True):
        d=out/'decisions'/case['id'];s=read(d/'result.json')
        assert read(d/'case.json')==case and m['game']==case['id'] and receipts[m['game']]['hash']==sha(d/'result.json')
        assert read(d/'worker/command.json')['cpuLane'] in lanes and read(d/'worker/execution.json')['returncode']==0
        assert sha(ROOT/m['path'])==m['digest'];game=read_game(ROOT/m['path']);frames=game['frames'];seat=int(case['side']=='black')
        for seq,packet in enumerate(case['packets'],1):
            ply=2*(seq-1)+seat;side=case['side']
            assert packet==dict(turn=seq,previous='-' if seq==1 else frames[ply-1]['move'],bank=frames[ply]['clocks'][seat],views=[frames[j][side] for j in range(0 if seq==1 else ply-1,ply+1)])
        partitions=['all',m['team'],'original36' if case in old else 'additional']
        if 'censored' in s:
            for part in partitions:stats[part]['censored']+=1
            details.append(dict(**m,censored=s['censored']));continue
        ev=evaluate(game,case,s);moves=ev['moves']
        timings.append(ev['seconds'])
        n=s['sample'];assert n==min(96,s['prefix'][-1]['positions'])
        eligible=sorted((a for a,x in s['menu'].items() if x[1]*8>=7*n and x[2]==0),
                        key=lambda a:(-s['menu'][a][1],-s['menu'][a][0],a))
        choice=s['native'] if not eligible or s['native'] in eligible else eligible[0]
        assert s['chosen']==choice and s['changed']==(choice!=s['native'])
        for part in partitions:
            a=stats[part];a['scored']+=1;a['changed']+=s['changed'];a['available']+=bool(ev['physicallyWinning'])
            for k,v in moves.items():a[k]+=v['secure']
            base_ok=moves['native']['secure'];new=moves['challenger']['secure']
            a['saved']+=new and not base_ok;a['spoiled']+=base_ok and not new
            a['missToMiss']+=s['changed'] and not base_ok and not new
            a['newImmediateLoss']+=moves['challenger']['unsafe'] and not moves['native']['unsafe']
            a['expertOnlyVsNative']+=moves['expert']['secure'] and not base_ok
            a['nativeOnlyVsExpert']+=base_ok and not moves['expert']['secure']
        details.append(dict(**m,**ev))
    a=stats['all'];teams={m['team'] for m in meta}
    assert a['changed']==sealed['changed']
    gate=(a['scored']>=40 and a['saved']-a['spoiled']>=4 and sum(stats[t]['saved']>stats[t]['spoiled'] for t in teams)>=2 and a['missToMiss']<=1 and not a['spoiled'] and not a['newImmediateLoss'])
    result=dict(gate=gate,stats=stats,observerMedianMs=1000*median(timings),observerP95Ms=1000*sorted(timings)[int(.95*(len(timings)-1))],review=sha(Path(__file__)),seal=sha(out/'sealed.json'),cases=details)
    save(out/'audit.json',result);print(json.dumps({k:v for k,v in result.items() if k!='cases'}))
if __name__=='__main__':main(Path(sys.argv[1]).resolve())
