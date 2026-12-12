"""Replay the archived actions, rebuild one shared search state, then fork once."""
import copy
import gzip
import json
import random
import socket
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.overflow_fork.family import COLORS, Game, Wire, close_group, log_game, referee


from benchmarks.clocked_overflow.family import prepare, read_gz


def run(p,spec,dest):
    old=ROOT/spec['origin']
    checkpoint=json.loads((old/'fork.json').read_text())
    archive=read_gz(old/'prefix.json.gz')
    focal=checkpoint['focal'];seat=COLORS.index(focal)
    pairs=[socket.socketpair() for _ in range(2)]
    wires=[Wire(s) for s,_ in pairs];fds=[s.fileno() for _,s in pairs]
    args=[str(ROOT/p['output']/'fork-host'),*map(str,fds),p['stockfish'],str(spec['seed']),
          str(spec['cap']),str(spec['baseWidth']),str(spec['rounds']),str(spec['roots']),str(seat)]
    proc=subprocess.Popen(args,pass_fds=fds,start_new_session=True);wires[0].pid=proc.pid
    for _,s in pairs:s.close()
    try:
        assert wires[0].read(120)=='READY'
        game=prepare(wires[0],archive,checkpoint)
        signatures=[]
        for wire in wires:
            tag,pid,signature=wire.read(180).split(' ',2)
            assert tag=='FORK';wire.pid=int(pid);signatures.append(signature)
        assert signatures[0]==signatures[1] and wires[0].pid==proc.pid and wires[1].pid!=proc.pid
        # Same focal seat, threshold, sampling salt, and each seat's committed
        # board count as the historical fork. Solver and interned history IDs
        # are rebuilt because the original job never serialized either tree.
        old_sig=checkpoint['signature'].split();sig=signatures[0].split()
        assert all(sig[j]==old_sig[j] for j in (0,1,2,4,12)),(sig,old_sig)
        modes=[1,2]
        if random.Random(spec['seed']+19017).randrange(2):modes.reverse()
        snap=dict(ply=checkpoint['ply'],focal=focal,fen=checkpoint['fen'],clocks=game.clocks,
                  archivedSignature=checkpoint['signature'],sharedSignature=signatures[0],modes=modes)
        (dest/'fork.json').write_text(json.dumps(snap)+'\n')
        rows=[]
        for i in (1,0):
            branch=copy.deepcopy(game);mode=modes[i];arm='deep' if mode==2 else 'clocked'
            args=f'{spec["width"]} {mode} {game.clocks[seat]} {spec["steps"]}'
            end=branch.play(wires[i],spec['limit'],width=args)
            log_game(dest,arm,branch,end)
            assert 'hit' not in end and (spec['stage']=='safety' or end['result']!='*')
            tr=branch.trace[len(game.trace):]; own=[t for t in tr if t['side']==focal]
            assert all(t['overflowSampleLimit']==(spec['width'] if t['side']==focal else spec['baseWidth']) for t in tr)
            assert all(t.get('clockPolicy') in ('full','witnesses','privateFallback') and
                       ((t['positions']==0)==(t['clockPolicy']=='privateFallback')) for t in own)
            assert all(not t['deepSearched'] or (t['deepFound'] and t['clockPolicy']=='witnesses') for t in own)
            if mode==1:
                assert all(t['deepAttempt']==0 for t in own)
            if spec['stage']=='safety':
                assert len(own)>=2 and any(t['clockResumes'] for t in own)
                assert any(t['clockQueue'] for t in own) and end['failedSide'] is None
            row=dict(arm=arm,**end,
                     points={'1-0':float(seat==0),'0-1':float(seat==1),'1/2-1/2':.5,'*':None}[end['result']],
                     turns=len(own),fallback=sum(t['clockPolicy']=='privateFallback' for t in own),
                     attempts=sum(t['deepAttempt'] for t in own),found=sum(t['deepFound']>0 for t in own),
                     searched=sum(t['deepSearched'] for t in own),deepSeconds=sum(t['deepSeconds'] for t in own))
            rows.append(row)
            if i==1:close_group(wires[i].pid);wires[i].pid=None
        return dict(ok=True,seed=spec['seed'],stage=spec['stage'],focal=focal,ply=snap['ply'],arms=rows)
    finally:
        for w in reversed(wires):close_group(w.pid);w.close()
        proc.wait(timeout=10)


if __name__=='__main__':
    plan,specfile=map(Path,sys.argv[1:]);dest=specfile.parent
    row=run(json.loads(plan.read_text()),json.loads(specfile.read_text()),dest)
    (dest/'score.json').write_text(json.dumps(row)+'\n')
