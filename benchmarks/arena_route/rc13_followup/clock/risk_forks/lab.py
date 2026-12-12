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

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'legacy'))
import fork_lab as fork

PLAN=json.loads((HERE/'protocol.json').read_text())
PARENT='v11-rc13';ENEMY='v10-rc19'
HOOK='''                        const size_t played=replace?best:searched;
                        if(seq>=12 && bank>=60. && scanned==current && played<actions.size() &&
                           uci(actions[played])==choice && whole[played]-least>=.05){
                            size_t alternative=actions.size();
                            for(size_t a=0;a<actions.size();++a){
                                if(whole[played]-whole[a]<.05)continue;
                                if(alternative==actions.size() || value[a]>value[alternative])alternative=a;
                            }
                            if(alternative<actions.size()){
                                m.text("auditOrdinary",choice);m.text("auditAlternative",uci(actions[alternative]));
                                m.set("auditChosenRisk",whole[played]);m.set("auditLowerRisk",whole[alternative]);
                                m.set("auditChosenValue",value[played]);m.set("auditLowerValue",value[alternative]);
                            }
                        }
'''


def build():
    receipts={}
    for name in (PARENT,ENEMY):
        package=fork.build(name)
        if name==PARENT:
            src=package/'native/brain.cpp'
            anchor='if(replace){m.text("kingSearchedMove",choice);choice=uci(actions[best]);}'
            src.write_text(fork.controller.replace(src.read_text(),anchor,anchor+'\n'+HOOK))
            subprocess.run(['c++','-O3','-std=c++17','-pthread',str(src),'-o',str(package/'bin/brain')],check=True)
        scores=[]
        for pkg in (fork.ARENA/'release'/name,package):
            raw=subprocess.check_output([sys.executable,'-B',HERE/'parity.py',pkg],text=True)
            scores.append(json.loads(raw.splitlines()[-1]))
        if scores[0]!=scores[1]:raise ValueError(('Parity mismatch',name))
        receipts[name]=dict(parity=scores[0],labBinary=hashlib.sha256((package/'bin/brain').read_bytes()).hexdigest())
    return receipts


def game(pair,color,fixture,dest):
    seed=PLAN['seed']+pair
    side=int(color=='black'); result=None;unserved=None
    with ExitStack() as scope:
        seats=[fork.seat(PARENT if i==side else ENEMY,c,seed+1_000_000*(i!=side),4 if fixture else 0,scope)
               for i,c in enumerate(fork.family.COLORS)]
        g=fork.family.Game()
        while True:
            result=fork.family.end(g)
            if result:break
            mover=g.seat
            row,failure=fork.family.decide(g,seats)
            if failure:result=failure;break
            trigger=(mover==side and row.get('decisionSource')=='search' and row.get('auditAlternative') is not None)
            if trigger and (row['move']!=row['auditOrdinary'] or
                            row['auditChosenRisk']-row['auditLowerRisk']<.05):
                raise ValueError(('Wrong trigger',pair,color,row['move']))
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
            return dict(pair=pair,color=color,forked=False,unserved=unserved,endings=dict.fromkeys(('stock','alternative'),result))
        moves={'stock':row['move'],'alternative':row['move'] if fixture else row['auditAlternative']}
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
        return dict(pair=pair,color=color,forked=True,order=order,unserved=None,moves=moves,ply=len(g.trace),clocks=clocks,
                    risks=[row.get('auditChosenRisk'),row.get('auditLowerRisk')],
                    endings={arm:r['ending'] for arm,r in receipts.items()})


if __name__=='__main__':
    thp=runpy.run_path(str(fork.ARENA/'release/v11-rc13/thp_policy.py'))['configure'](allow_unsupported=False)
    if not thp['disabled']:raise RuntimeError('THP memory policy unavailable')
    if sys.argv[1]=='build':out=build();dst=HERE/'build.json'
    else:
        dst=Path(sys.argv[4])/'result.json'
        out=game(int(sys.argv[2]),sys.argv[3],sys.argv[1]=='fixture',dst.parent)
    with dst.open('x') as f:json.dump(out,f,allow_nan=False)
