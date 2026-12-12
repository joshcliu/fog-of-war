"""Recount each color pair and measure when a completed search used learned weights."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import sha,stats
from benchmarks.rc1_reply_posterior.study import gz,read
from benchmarks.v5_deadline_reserve.visible_threats import proven_attack


def timing(values):
    s=sorted(values)
    return dict(median=median(s),p95=s[(95*len(s)-1)//100],maximum=s[-1]) if s else {}


def inspect_terminal(g,d,side,trace):
    if g['reason']!='King capturable':return None
    board=referee.FowBoard()
    for frame in g['frames'][1:-1]:board.push(board.parse_uci(frame['move']))
    loser='white' if board.turn else 'black'
    before,end=g['frames'][-2:]
    per=before[loser];chosen=board.parse_uci(end['move'])
    assert per==referee.observation(board,board.turn)
    alternatives=[]
    for m in referee.fow_moves(board):
        board.push(m)
        if board.king(board.turn) is None or not board.is_attacked_by(board.turn,board.king(not board.turn)):
            alternatives.append(m.uci())
        board.pop()
    proof=proven_attack(per,chosen,board.turn)
    board.push(chosen)
    attackers=[referee.chess.square_name(s) for s in board.attackers(board.turn,board.king(not board.turn))]
    assert attackers and set(proof)<=set(attackers)
    if loser==side:
        row=trace[(end['ply']-1)//2] if len(trace)>(end['ply']-1)//2 else {}
    else:
        row=trace[(end['ply']-2)//2] if end['ply']>=2 and len(trace)>(end['ply']-2)//2 else {}
    return dict(game=d.name,loser=loser,seat=side,ply=end['ply'],losingMove=end['move'],attackers=attackers,
        visibleAttackers=[s for s in attackers if per[referee.chess.parse_square(s)] not in ('?','-')],safe=alternatives,
        previousCandidateAction=row.get('move'),weighted=bool(row.get('replyApplied')),source=row.get('decisionSource'),
        nativeRoots=row.get('rootWorlds'),worlds=row.get('positions'),priorTV=row.get('replyVariation'))


def audit(out):
    p=read(out/'protocol.json');build=read(out/'build.json')
    assert sha(out/'brain')==build['binary']
    assert sha(ROOT/p['reserveBrain'])==build['parent']==p['remoteHashes'][p['reserveBrain']]
    assert sha(ROOT/p['original'])==p['remoteHashes'][p['original']]
    for f,digest in build['sources'].items():assert sha(out/'sources'/f)==digest
    report={}
    for op in ('reserve','frozen'):
        panel=[];active=[];attempts=[];sources=Counter();terminal=[];bycolor=Counter()
        failures=[];memory=[];records=0;applied_games=0;off=expired=0
        for f in sorted((out/'match').glob(op+'-*/spec.json')):
            d=f.parent;spec=read(f);seat=int(spec['color']=='black')
            receipt=read(d/'receipt.json');assert receipt['roles'][seat]=='candidate' and receipt['roles'][1-seat]==op
            assert receipt['clock']==[180,2]
            for i,cmd in enumerate(receipt['commands']):
                assert int(cmd[cmd.index('--seed')+1])==spec['seed']+(i!=seat)*1000000
                if i==seat:
                    assert 'FOGITOS_LAST_REPLY_WEIGHTS=1' in cmd and cmd[cmd.index('--brain')+1].endswith('/'+p['output']+'/brain')
                else:
                    assert 'FOGITOS_LAST_REPLY_WEIGHTS=1' not in cmd
                    assert any(a.endswith('/'+p['reserveBrain' if op=='reserve' else 'original']) for a in cmd)
            exe=read(d/'worker'/'execution.json');assert exe['returncode']==0
            memory.append(exe['peakProcessTreeRssBytes'])
            g=gz(d/'replay.json.gz');audit_frames(g,10000)
            points=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(seat==0))
            if g.get('failedSide'):failures.append(dict(game=d.name,side=g['failedSide'],reason=g['reason']))
            panel.append(dict(seed=spec['seed'],color=spec['color'],points=points,failedSide=g.get('failedSide'),ok=True))
            bycolor[spec['color']]+=points
            for i,color in enumerate(('white','black')):
                with gzip.open(d/(color+'.jsonl.gz'),'rt') as stream: trace=list(map(json.loads,stream))
                moves=[r['move'] for r in g['frames'][1+i::2]];n=min(len(moves),len(trace))
                assert [r['move'] for r in trace[:n]]==moves[:n] and len(moves)-1<=len(trace)<=len(moves)+int(g.get('failedSide')==color)
                if i!=seat:
                    assert not any(r.get('replyApplied') for r in trace)
                    continue
                decision=[r for r in trace[:n] if r.get('replyApplied')]
                active.extend(decision);applied_games+=bool(decision)
                attempts.extend(r['replyWeightSeconds'] for r in trace[:n] if r.get('replyAttempted'))
                expired+=sum(bool(r.get('replyExpired')) for r in trace[:n])
                off+=sum(r.get('decisionSource')=='search' and not r.get('replyApplied') for r in trace[:n])
                records+=n
                sources.update(r['decisionSource'] for r in trace[:n])
                for r in decision:
                    assert r['decisionSource']=='search' and r['replyAttempted'] and not r['replyExpired']
                    assert r['overflowUpdates']==0 and 0<r['replyParents']<=8192 and 1<r['freshWorlds']<=256
                event=inspect_terminal(g,d,color,trace[:n])
                if event:terminal.append(event)
        assert {(r['seed'],r['color']) for r in panel}=={(s,c) for s in range(p['firstSeed'],p['firstSeed']+25) for c in ('white','black')}
        metrics=stats(panel)
        assert metrics['points']==read(out/'summary.json')[op]['points']
        assert applied_games==read(out/'summary.json')[op]['appliedGames']
        report[op]=dict(**metrics,byColor=bycolor,wdl=[sum(r['points']==x for r in panel) for x in (1,.5,0)],
            peakGiB=max(memory)/2**30,failures=failures,decisions=records,changedPriorGames=applied_games,active=len(active),
            otherSearchedTurns=off,expires=expired,attemptTimeMs=timing([t*1000 for t in attempts]),
            exposureToPrior=timing([r['pmax'] for r in active]),zeroPmax=sum(r['pmax']==0 for r in active),
            priorTV=timing([r['replyVariation'] for r in active]),sources=sources,terminal=terminal)
    return report


if __name__=='__main__':
    report=audit(Path(sys.argv[1]).resolve())
    with Path(sys.argv[2]).open('x') as dest:
        json.dump(report,dest,indent=2)
        dest.write('\n')
