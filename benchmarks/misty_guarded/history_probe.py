"""Equal-budget private-history usability probe, usable with frozen V1 Python."""
import argparse
import importlib
import json
from pathlib import Path
import random
import sys
import time
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def replay(plan,out,package,stockfish):
    module=importlib.import_module(package+'.adapter');module.configure(stockfish)
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from fow_chess.visibility import visible_squares,piece_map_for_squares
    histories=[];overshoots=[]
    def save(name,value):(out/name).write_text(json.dumps(value,indent=2)+'\n')
    for group,files in [('development',plan['privateCases']),('prior-validation',plan['additionalRegressionCases']),('validation',plan['validationCases'])]:
        for file in files:
            data=json.loads((ROOT/file).read_text());side=data['perspective']=='white'
            e=module.LedgerEnumerator(side,plan['diagnosticSeed']);h=PrivateHistory(side);rows=[]
            for event in data['events']:
                assert not set(event)-{'kind','observation','ownMove'}
                obs=h.accept(event['observation'])
                if event['kind']=='initial':continue
                if event['kind']=='own':e.update_own_move(chess.Move.from_uci(event['ownMove']),obs)
                else:e.update_opp_move(obs)
                if (h.ply%2==0)==side:
                    for sl in e.advance(time.monotonic()+1.):
                        overshoots.append(max(0.,sl['seconds']-sl['allowance']))
                    indices=random.Random(plan['diagnosticSeed']+h.ply).sample(range(e.size),min(32,e.size))
                    for fen in e.native.get_by_index(indices):
                        b=chess.Board(fen);vis=visible_squares(b,side)
                        assert b.turn==side and vis==obs.visibility_mask and piece_map_for_squares(b,vis)==obs.visible_pieces
                    s=e.native.stats();assert s[0]<=262144 and s[1]<=262144 and s[2]<=1001
                    row=dict(ply=h.ply,size=e.size,stats=s,coverage=e.snapshot.coverage)
                    if hasattr(e.native,'audit_queue'):
                        assert e.native.audit_queue();row['scheduling']=e.native.scheduling_stats()
                    if hasattr(e.native,'batch_stats'):
                        row['batchStats']=e.native.batch_stats();assert row['batchStats'][1]<=32
                    rows.append(row);save(data['id']+'.json',rows)
            histories.append(dict(id=data['id'],group=group,turns=len(rows),unavailable=sum(x['size']==0 for x in rows),
                healthyUnavailable=sum(x['size']==0 for x in rows if x['ply']<=12)))
            save('historical-summary.json',histories)
    save('history-overshoots.json',overshoots)
    return histories,overshoots


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--output',type=Path)
    p.add_argument('--package',choices=['benchmarks.misty_scheduled','benchmarks.misty_guarded']);p.add_argument('--stockfish')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    histories,overshoots=replay(json.loads(a.plan.read_text()),a.output,a.package,a.stockfish)
    print(json.dumps(dict(histories=histories,maxOvershoot=max(overshoots,default=0),strengthEvidence=False)),flush=True)
if __name__=='__main__':main()
