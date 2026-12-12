"""Link terminal results to paired opponent replies and material trajectories."""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.material_exchange.study import audit as live_audit
from benchmarks.plan_returns.native_ensemble_returns import audit as release_audit
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.exchange_branches.proposal import VALUE,line

def material(board,side):
    return sum(VALUE[t]*(len(board.pieces(t,side))-len(board.pieces(t,not side))) for t in range(1,6))

def review(p,planpath):
    root=ROOT/p['output']
    release_panel=p['runner']=='benchmarks/plan_returns/native_ensemble_returns.py'
    verified=(release_audit if release_panel else live_audit)(p,root)
    assert verified==read(root/'review.json')
    pins=read(root/'pins.json')
    assert read(root/'protocol.json')==p
    assert all(pins[k]==v for k,v in {**p['remoteHashes'],**p['hashes']}.items())
    for name,digest in pins.items():
        f=ROOT/name
        if f.is_file():assert sha(f)==digest, name
    cells=defaultdict(dict)
    terminal=Counter()
    all_rows=[]
    for j in p['jobs']:
        c=p['cases'][str(j['parent'])]
        b,reps,clocks,history=position(p,c)
        side=b.turn
        base=material(b,side)
        folder=root/f"branch-{j['index']:04d}"
        r=read(folder/'result.json')
        if release_panel:
            for seat in ('white','black'):
                cmd=read(folder/seat/'command.json')
                if seat==c['side'] or j['opponent']=='release':
                    assert cmd[cmd.index('--payload')+1].endswith('/'+p['payload'])
                else:
                    assert any(arg.endswith('/benchmarks/correction_returns/resolve_actor.py') for arg in cmd)

        moves=[json.loads(x)['move'] for x in (folder/'moves.jsonl').read_text().splitlines()]
        assert moves[0]==c['actions'][j['action']]
        terminal[r['reason']]+=1
        net={}
        is_capture=None
        for i,move in enumerate(moves[:12],1):
            m=b.parse_uci(move)
            if i==2:
                is_capture=b.is_capture(m) or bool(m.promotion)
            b.push(m)
            if all(b.king(s) is not None for s in chess.COLORS):
                net[i]=material(b,side)-base
        who=c['side']
        score={'1-0':float(who=='white'),'0-1':float(who=='black'),'1/2-1/2':.5}[r['result']]
        detail=dict(origin=j['parent'],opponent=j['opponent'],repeat=j['repeat'],action=j['action'],score=score,
                    plies=len(moves),openingMoves=moves[:5],replyTactical=is_capture,net=net,reason=r['reason'])
        all_rows.append(detail)
        cells[j['parent'],j['opponent'],j['repeat']][j['action']]=detail
    effects=defaultdict(list)
    by_origin=defaultdict(list)
    reply_modes=defaultdict(Counter)
    for (origin,op,repeat),pair in cells.items():
        native,new=pair[0],pair[1]
        by_origin[origin].append(new['score']-native['score'])
        for ply in (2,3,6,12):
            if ply in native['net'] and ply in new['net']:
                effects[ply].append(new['net'][ply]-native['net'][ply])
        for k in (0,1):
            reply_modes[k][str(pair[k]['replyTactical'])]+=1
    origins=[]
    for c in p['cases'].values():
        board,_,_,history=position(p,c)
        profiles=[line(board,chess.Move.from_uci(a)) for a in c['actions']]
        origins.append(dict(index=c['index'],color=c['side'],ply=c['ply'],actions=c['actions'],trueBoardClasses=profiles,
                            materialBefore=material(board,board.turn),source=c['sourceFolder'],private=c['proposal'],
                            pointsChange=sum(by_origin[c['index']])))
    return dict(origins=origins,verified=verified,planSha256=sha(planpath),receiptsSha256=sha(root/'review.json'),terminalReasons=terminal,
                replyModes=reply_modes,materialAmongBothLive={k:dict(pairs=len(v),change=mean(v)) for k,v in effects.items()},
                changeByOrigin={o:sum(v) for o,v in by_origin.items()},branches=all_rows)

if __name__=='__main__':
    path=Path(sys.argv[1])
    p=read(path)
    with compute_slot('independently replay full-menu terminal interventions and compare paired trajectories'):
        r=review(p,path)
        dest=ROOT/p['output']/'challenger-review.json'
        if not dest.exists():save(dest,r)
        else:assert read(dest)==json.loads(json.dumps(r))
        print({k:v for k,v in r.items() if k not in ('branches','changeByOrigin','origins')})
