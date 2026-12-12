"""Descriptive guard transitions in completed games; no actor or search runs."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def main():
    import chess
    import referee
    from benchmarks.compute_slot import compute_slot
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=json.loads(args.plan.read_text())
    with compute_slot(plan['id']):
        for name,digest in plan['hashes'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
        study=json.loads((ROOT/plan['studyPlan']).read_text());folder=ROOT/study['output']
        assert json.loads((folder/'gate.json').read_text())['clean']
        totals=Counter();events=[]
        for spec in study['screen']:
            directory=folder/spec['id']/'game'
            replay=json.loads((directory/'replay.json').read_text())
            boards=[];board=referee.FowBoard()
            for frame in replay['frames']:
                if frame['ply']:board.push(chess.Move.from_uci(frame['move']))
                boards.append(board.copy())
            for actor in ('candidate','opponent'):
                side=spec['white'] if actor=='candidate' else not spec['white']
                for text in (directory/(actor+'-metrics.jsonl')).read_text().splitlines():
                    row=json.loads(text);guard=row.get('kingGuard') or {}
                    if not guard.get('completed') or not guard.get('counts'):continue
                    counts=guard['counts'];values=guard.get('values',{})
                    totals[actor+'-decisions-with-independent-table']+=1
                    def danger(move):
                        b=boards[row['ply']].copy();m=chess.Move.from_uci(move)
                        assert m in referee.fow_moves(b)
                        b.push(m);king=b.king(side)
                        return king is not None and b.is_attacked_by(not side,king)
                    for change in row['guards']:
                        if not change['completed'] or change['input']==change['output']:continue
                        before,after=change['input'],change['output']
                        totals[actor+'-changed-guards']+=1
                        if before not in counts or after not in counts:
                            totals[actor+'-missing-action-in-independent-table']+=1
                            continue
                        n0,r0=counts[before];n1,r1=counts[after]
                        assert n0>0 and n1>0
                        delta=r1/n1-r0/n0
                        direction='risk-increase' if delta>1e-12 else 'risk-decrease' if delta< -1e-12 else 'risk-equal'
                        totals[actor+'-'+direction]+=1
                        d0,d1=danger(before),danger(after)
                        totals[actor+'-introduced-actual-immediate-danger']+=not d0 and d1
                        totals[actor+'-removed-actual-immediate-danger']+=d0 and not d1
                        events.append(dict(game=spec['id'],actor=actor,side='white'if side else'black',
                            ply=row['ply'],guard=change['name'],before=before,after=after,
                            independentRiskBefore=r0/n0,independentRiskAfter=r1/n1,
                            independentCountBefore=counts[before],independentCountAfter=counts[after],
                            estimatedValueBefore=values.get(before),estimatedValueAfter=values.get(after),
                            actualDangerBeforePosthoc=d0,actualDangerAfterPosthoc=d1,
                            finalMove=row['move'],source=row['source'],mainWorlds=row.get('mainCurrentWorlds',row['currentWorlds']),
                            result=replay['result']))
        result=dict(completed=True,descriptiveOnly=True,noPolicyChange=True,noStrengthInference=True,
            independentTableMayDifferFromGuardSample=True,truthOnlyPosthoc=True,
            totals=dict(totals),events=events)
        output=ROOT/plan['output'];output.mkdir(exist_ok=False)
        (output/'analysis.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result['totals'],indent=2))


if __name__=='__main__':main()
