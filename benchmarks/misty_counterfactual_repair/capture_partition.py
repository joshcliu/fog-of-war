"""Capture an actual private-query tree mismatch without rerunning its game."""
import argparse
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(p):return json.loads(Path(p).read_text())


def export(plan,out):
    # Referee truth/other-player observations are deliberately not exported.
    events=read(ROOT/plan['replay'])['protocol']['events'];obs={};moves={};clocks={}
    for e in events:
        if e['side']!='white' or e['ply']>plan['targetPly']:continue
        s=e['text'];ply=e['ply']
        if e['direction']=='input':
            if len(s)==64 and set(s)<=set('?-PNBRQKpnbrqk'):obs[ply]=s
            else:
                try:clocks[ply]=float(s)
                except ValueError:pass
        elif s.startswith('move '):moves[ply]=s.split()[1]
    assert sorted(obs)==list(range(plan['targetPly']+1))
    private=dict(observations=[obs[i] for i in range(plan['targetPly']+1)],ownMoves=moves,
        clock=clocks[plan['targetPly']],side='white',targetPly=plan['targetPly'])
    save(out/'private.json',private);save(out/'private-seal.json',dict(sha256=sha(out/'private.json')))


def probe(plan,index,out):
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_counterfactual_repair.partition import canonical
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_hidden_captor.integration import portable_read
    runtime=read(ROOT/plan['manifest']);configure(runtime['stockfish'],enabled=True)
    os.environ['FOW_EQ_CF_REACH']='1'
    import fow_bounded
    path=ROOT/plan['output']/'private.json';assert sha(path)==read(path.parent/'private-seal.json')['sha256']
    data=read(path);seed=plan['seedStart']+index;c=Controller(True,seed)
    original=fow_bounded.EqProxy;captured=[]
    class Watched(original):
        def __getattr__(self,name):
            fn=super().__getattr__(name)
            if name!='equilibrium_pass_reach_weighted':return fn
            def call(*args,**kw):
                try:return fn(*args,**kw)
                except ValueError as exc:
                    if 'inconsistent owner/actions' not in str(exc):raise
                    info=int(str(exc).split()[-1]);nodes=[]
                    for nid in range(self.engine.tree_kluss_sizes()[0]):
                        if self.engine.node_infoset(nid)!=info:continue
                        keys,children=self.engine.node_children(nid)
                        if not keys:continue
                        fen=self.engine.node_fen(nid);b=FowBoard(fen)
                        moves=sorted(canonical(b,k) for k in keys)
                        nodes.append(dict(node=nid,fen=fen,keys=sorted(keys),moves=moves,
                            refereeMoves=sorted(m.uci() for m in fow_moves(b)),
                            observation=observation(b,b.turn),white=b.turn,
                            ownCastling=''.join(x for x in fen.split()[2] if x!='-' and x.isupper()==b.turn),
                            ep=fen.split()[3],ownPieces=sorted((sq,p.symbol()) for sq,p in b.piece_map().items() if p.color==b.turn)))
                    captured.append(dict(info=info,nodes=nodes,error=str(exc),treeNodes=self.engine.tree_kluss_sizes()[0]))
                    raise
            return call
    fow_bounded.EqProxy=Watched
    try:
        for ply,s in enumerate(data['observations']):
            if str(ply-1) in data['ownMoves']:c.own=chess.Move.from_uci(data['ownMoves'][str(ply-1)])
            c.accept([s])
        t=time.monotonic();c.enum.advance(t+plan['offlineBeliefSeconds']);belief=time.monotonic()-t
        before=dict(worlds=c.enum.size,finished=c.enum.native.finished(),snapshot=c.enum.snapshot.__dict__,
            truncated=c.enum.native.stats()[4],seconds=belief)
        move=None;error=None;row=None
        if c.enum.size:
            try:
                with patch.object(Path,'read_text',portable_read):move,row=c.play([],data['clock'],1.,plan['fixedIterations'])
            except ValueError as exc:
                if 'inconsistent owner/actions' not in str(exc):raise
                error=str(exc)
        if row:save(out/'decision.json',row)
        return dict(passed=True,seed=seed,before=before,unavailable=c.enum.size==0,error=error,captured=captured,
            chosen=move.uci() if move else None,roots=c.strategy._engine.last_root_fens,
            reconstitutedHistory=True,exactHistoricalSearch=False,newGames=0,strengthEvidence=False)
    finally:c.close();fow_bounded.EqProxy=original


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.index is not None:
        save(a.output/'result.json',probe(plan,a.index,a.output));return
    assert read(ROOT/plan['priorGate'])['passed']
    with locked_job(a.plan) as job:
        export(plan,job.out);results=[]
        job.env['PYTHONPATH']=os.pathsep.join([str(ROOT/plan['build']/'native'),str(ROOT/plan['build']/'source/src'),str(ROOT)])
        for i in range(plan['queries']):
            folder=job.run(f'capture-{i}',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--index',i,'--output',job.out/f'capture-{i}'],plan['processSeconds'])
            result=read(folder/'result.json');assert result['passed'];results.append(result)
        save(job.out/'gate.json',dict(passed=True,captured=sum(bool(r['captured']) for r in results),results=results,
            sourcePins=len(plan['hashes']),completedAt=datetime.now(timezone.utc).isoformat(),
            newGames=0,exactHistoricalSearch=False,strengthEvidence=False,goalComplete=False,
            next='Review captured nodes; no automatic repair or games. No captures means preserve negative and stop this diagnostic.'))


if __name__=='__main__':main()
