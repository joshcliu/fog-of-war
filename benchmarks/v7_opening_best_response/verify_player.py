"""Verify private table lookup and actual-move feedback through the normal protocol."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, replay, scorer_env, referee, write


def verify(p, player, dest):
    dest.mkdir(exist_ok=False)
    env=scorer_env(ROOT,sys.executable)|{'FOW_PRIOR_MODEL':str(ROOT/p['model']),
          'OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}
    results=[]
    for side,seat in enumerate(('white','black')):
        b=referee.FowBoard()
        f=[referee.make_frame(b,[180.,180.])]
        own,other=('a2a3','d7d5') if side==0 else ('a7a6','g1f3')
        def play(move):
            b.push(b.parse_uci(move));f.append(referee.make_frame(b,[180.,180.],move))
        if side:play('e2e4')
        initial=[r[seat] for r in f]
        start=hashlib.sha256(('v7-opening-v1/'+seat).encode()).digest()
        key=hashlib.sha256(start+('|-|'+'|'.join(initial)).encode()).hexdigest()
        play(own);play(other)
        policy={'white':{},'black':{}};policy[seat][key]=own
        table=dest/(seat+'-fixture.json');write(table,policy)
        metrics=dest/(seat+'-metrics.jsonl')
        packet=['fow',('w','b')[side]+' 180 2',*initial,'180',f[-2][seat],f[-1][seat],'180']
        cmd=[sys.executable,'-u',str(player),'--role','candidate','--brain',str(ROOT/p['reader']),
             '--engine',str(ROOT/p['engine']),'--policy',str(table),'--seed','3389600021','--rounds','4','--metrics',str(metrics)]
        proc=subprocess.run(cmd,input='\n'.join(packet)+'\n',text=True,capture_output=True,
                            env=os.environ|env,check=True,timeout=60)
        lines=proc.stdout.splitlines();assert len(lines)==3 and lines[:2]==['ready','move '+own],lines
        rows=[json.loads(s) for s in metrics.read_text().splitlines()]
        frozen=replay(ROOT/p['brain'], ROOT/p['engine'], env,3389600021,f+[{}],seat,2)
        assert len(rows)==len(frozen)==2 and rows[0]['bookChanged'] and not rows[1]['bookChanged']
        assert [r['bookNative'] for r in rows]==[r['move'] for r in frozen]
        assert rows[1]['move']==frozen[1]['move'] and lines[2]=='move '+rows[1]['move']
        results.append(dict(seat=seat,first=rows[0]['bookNative'],selected=own,
                            second=rows[1]['move'],expected=frozen[1]['move']))
    write(dest/'receipt.json',dict(playerSha256=digest(player),cases=results))


if __name__=='__main__':
    p=json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot('v7-natural-opening-player-parity'):
        verify(p,Path(sys.argv[2]),Path(sys.argv[3]))
