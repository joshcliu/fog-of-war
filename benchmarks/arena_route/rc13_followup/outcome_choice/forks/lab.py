"""Collect a natural prefix once, then play both choices from the same clock and private state."""
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'legacy'))
import fork_lab as fork

PLAN=json.loads((HERE/'protocol.json').read_text())
PARENT='v11-rc13'
FIXED=fork.ARENA/'runs/rc13-castling-package-20261130-v1/extracted'
sys.path.insert(0,str(fork.MAIN/'vendor/mit-starter'))
from study import PrivateHistory
from choose import alternatives
HOOK='''                        const size_t played=replace?best:searched;
                        if(seq>=20 && seq%5==0 && bank>=20. && !replace && scanned==current && played<actions.size() && uci(actions[played])==choice){
                            std::ostringstream report;
                            report<<std::setprecision(17);
                            for(size_t i=0;i<actions.size();++i)report<<uci(actions[i])<<","<<value[i]<<","<<whole[i]<<" ";
                            m.text("outcomeOptions",report.str());m.text("outcomeOriginal",choice);
                        }
'''

def build():
    receipts={}
    for name in (PARENT,*PLAN["packages"]):
        package=fork.build(name)
        if name==PARENT:
            src=package/'native/brain.cpp'
            anchor='if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}'
            src.write_text(fork.controller.replace(src.read_text(),anchor,anchor+'\n'+HOOK))
            subprocess.run(['c++','-O3','-std=c++17','-pthread',str(src),'-o',str(package/'bin/brain')],check=True)
        scores=[]
        for pkg in (FIXED if name==PARENT else fork.ARENA/'release'/name,package):
            raw=subprocess.check_output([sys.executable,'-B',fork.ARENA/'runs/rc13-castling-leaf-repair-20261130-v1/parity.py',pkg,fork.ARENA/'runs/rc13-castling-leaf-repair-20261130-v1/parity'],text=True)
            scores.append(json.loads(raw.splitlines()[-1]))
        if scores[0]!=scores[1]:raise ValueError(('Parity mismatch',name))
        receipts[name]=dict(parity=scores[0],labBinary=hashlib.sha256((package/'bin/brain').read_bytes()).hexdigest())
    return receipts


def game(enemy,pair,color,fixture,dest):
    seed=PLAN['seeds'][enemy]+pair
    side=int(color=='black'); result=None;unserved=None
    with ExitStack() as scope:
        seats=[fork.seat(PARENT if i==side else enemy,c,seed+1_000_000*(i!=side),4 if fixture else 0,scope)
               for i,c in enumerate(fork.family.COLORS)]
        g=fork.family.Game()
        history=PrivateHistory(color=='white')
        recommendation=None
        model_seconds=0.
        while True:
            terminal=fork.family.referee.outcome(g.board,g.repetitions)
            result=dict(result=terminal[0],reason=terminal[1],failedSide=None) if terminal else None
            if result is None and len(g.trace)>=1000:result=dict(result='1/2-1/2',reason='Move limit reached',failedSide=None)
            if result:break
            mover=g.seat
            row,failure=fork.family.decide(g,seats)
            if failure:result=failure;break
            trigger=False
            if mover==side:
                begin=time.monotonic()
                view=g.wire_input[side][-2]  # Last 64-square view sent across this player's wire.
                if len(view)!=64 or row['decision']!=history.turn+1:raise ValueError('Private protocol desynchronized')
                recommendation=alternatives(history,view,row['move'],row) if unserved is None and g.clocks[side]>=20. else None
                history.decision(view,row['move'])
                elapsed=time.monotonic()-begin;g.clocks[side]-=elapsed;model_seconds+=elapsed
                if g.clocks[side]<=0:
                    result=g.forfeit('Time forfeit');break
                trigger=recommendation is not None
            if (fixture and mover==side and row['decision']==3) or (trigger and unserved is None):
                if any(seat.context is None for seat in seats):
                    if fixture:raise ValueError('Busy default-off fixture')
                    unserved=len(g.trace)
                else:
                    break
            result=fork.family.commit(g,row)
            if result:break
        if result:
            if fixture:raise ValueError('Unexpected fixture ending')
            fork.family.log_game(dest,'shared',g,result)
            return dict(opponent=enemy,pair=pair,color=color,forked=False,unserved=unserved,endings=dict.fromkeys(('stock','alternative'),result))
        moves={'stock':row['move'],'alternative':row['move'] if fixture else recommendation['alternative']}
        if not fixture and len(set(moves.values()))!=2:raise ValueError('Degenerate intervention')
        clocks=g.clocks.copy();clocks[side]+=2
        clocks=[round(x,6) for x in clocks]
        fork.family.log_game(dest,'prefix',g,dict(result='*',reason='private decision'))
        order=list(moves)
        if hashlib.sha256(f'{seed}-{color}'.encode()).digest()[0]%2:order.reverse()
        receipts={}
        for arm in order:
            receipts[arm]=fork.continuation(g,seats,row,moves[arm],clocks,2 if fixture else None)
            with gzip.open(dest/(arm+'.json.gz'),'xt') as f:json.dump(receipts[arm],f,separators=(',',':'))
        s,a=receipts['stock'],receipts['alternative']
        if s['signatures']!=a['signatures'] or s['clocks']!=a['clocks']:raise ValueError('Mismatched live fork')
        if fixture and (s['moves']!=a['moves'] or s['ending']!=a['ending']):raise ValueError('Equal-action twins diverged')
        return dict(opponent=enemy,pair=pair,color=color,forked=True,order=order,unserved=None,moves=moves,ply=len(g.trace),clocks=clocks,
                    model=recommendation,modelSeconds=model_seconds,
                    endings={arm:r['ending'] for arm,r in receipts.items()})


if __name__=='__main__':
    thp=runpy.run_path(str(fork.ARENA/'release/v11-rc13/thp_policy.py'))['configure'](allow_unsupported=False)
    if not thp['disabled']:raise RuntimeError('THP memory policy unavailable')
    if sys.argv[1]=='build':out=build();dst=HERE/'build.json'
    else:
        dst=Path(sys.argv[5])/'result.json'
        out=game(sys.argv[2],int(sys.argv[3]),sys.argv[4],sys.argv[1]=='fixture',dst.parent)
    with dst.open('x') as f:json.dump(out,f,allow_nan=False)
