"""V2 fixture correction: current partial ledgers are valid controller inputs."""
import argparse
import json
from pathlib import Path
import sys
import time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.continual_search.discovery_qualification import initialize,accept_prefix,audit_analysis,contracts
from benchmarks.continual_search.exploration_probe import save


def clocked(plan,index,out):
    import chess
    from benchmarks.continual_search.controller_discovery import Controller
    from referee import FowBoard,observation,fow_moves
    case=plan['cases'][index];feature=json.loads((ROOT/case['path']).read_text());side=feature['side']=='white';results=[]
    for arm in case['order']:
        c=initialize(plan,side,case['seed'],out,arm,Controller,directed=arm=='directed')
        try:
            # Build the prior private endpoint off-clock, then charge the last
            # own/opponent observations and all decision work to this turn.
            split=max(1,len(feature['observations'])-2)
            accept_prefix(c,feature,split)
            c.enum.advance(time.monotonic()+plan['preparationSeconds'])
            save(out/(arm+'-prelude.json'),dict(stats=list(c.enum.native.stats()),
                finished=c.enum.native.finished(),size=c.enum.size,snapshot=c.enum.snapshot.__dict__,
                endpoint=len(c.enum.events),digest=c.enum.digest,historyPly=c.history.ply))
            c.enum.validate(c.enum.snapshot)
            assert str(split-1) in feature['ownMoves']
            c.own=chess.Move.from_uci(feature['ownMoves'][str(split-1)])
            move,row=c.play(feature['observations'][split:],case['clock'],2.)
            save(out/(arm+'-decision.json'),row)
            assert row['source']!='emergency','No completed initial policy'
            assert row['seconds']<=row['budgetSeconds']+plan['maxOvershootSeconds']
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert move in c.history.legal_moves()
            for phase in ('initialSearch','refinedSearch'):
                if row[phase]:audit_analysis(row[phase],side)
            assert row['search']['publishedAnalysis']['selected']==move.uci()
            assert row['search']['publishedAnalysis']['policy']==row['search']['policy']
            for r in row['search']['publishedAnalysis']['roots']:
                b=FowBoard(r['fen']);assert observation(b,side)==c.history.current and move in fow_moves(b)
            results.append(dict(arm=arm,move=move.uci(),seconds=row['seconds'],budget=row['budgetSeconds'],
                source=row['source'],beliefSeconds=row['beliefSeconds'],worlds=row['currentWorlds'],
                probed=row['discovery'].get('processed',0),added=len(row['addedFens']),
                witnesses=row['discovery'].get('witnessCount',0),initialIterations=row['initialSearch'].get('iterations',0),
                refinedIterations=row['refinedSearch'].get('iterations',0),error=row['error']))
        finally:c.close()
    return dict(passed=True,case=case['id'],arms=results,strengthEvidence=False,
                priorHistoryPreparedOffClock=True,lastTransitionAndDecisionCharged=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--mode',choices=['contracts','clocked'],required=True);ap.add_argument('--index',type=int,default=0)
    a=ap.parse_args();plan=json.loads(a.plan.read_text())
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(ROOT/plan['stockfish'],enabled=True)
    try:
        result=contracts(plan['contractSeed']) if a.mode=='contracts' else globals()[a.mode](plan,a.index,a.output)
        save(a.output/'result.json',result)
    except BaseException as exc:save(a.output/'failure.json',dict(error=repr(exc)));raise


if __name__=='__main__':main()
