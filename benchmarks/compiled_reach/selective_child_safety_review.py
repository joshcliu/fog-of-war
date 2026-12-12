"""Account for every played game of the stopped selective-child safety screen."""
from collections import Counter,defaultdict
from pathlib import Path
from statistics import mean
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.misty_goal_roster.match import replay_truth
from benchmarks.submission_composition.study import read,save,sha
from referee import chess,FowBoard,fow_moves,observation


def audit(path):
    plan=read(path);out=ROOT/plan['output']
    assert read(out/'protocol.json')==plan
    attempts=[json.loads(s) for s in (out/'attempts.jsonl').read_text().splitlines()]
    assert len(attempts)==8 and all(not a['ok'] for a in attempts)
    assert not list(out.glob('memory/population-*/game/summary.json'))
    scores=defaultdict(Counter);actors=defaultdict(Counter);bad=[];saved=[];ends=[];pins={}
    for spec in (g for g in plan['games'] if g['stage']=='safety'):
        game=out/'memory'/spec['id']/'game'
        record=read(game/'summary.json');replay=read(game/'replay.json');clock=plan['clocks']['safety']
        assert any(a['game']==record for a in attempts)
        assert record['failure'] is None and record['result']==replay['result'] and record['reason']==replay['reason']
        replay_truth(replay,clock)
        assert all(record[k]==v for k,v in spec.items())
        expected=.5 if record['result']=='1/2-1/2' else float((record['result']=='1-0')==(spec['color']=='white'))
        assert record['score']==expected
        scores[spec['opponent']].update(games=1,points=expected)
        assert (game/'audit-failure.json').is_file()
        for f in ('replay.json','candidate.jsonl','opponent.jsonl','summary.json','audit-failure.json'):
            pins[str((game/f).relative_to(ROOT))]=sha(game/f)
        for role in ('candidate','opponent'):
            side=spec['color'] if role=='candidate' else {'white':'black','black':'white'}[spec['color']]
            seat=side=='white'
            label='selective' if role=='candidate' else spec['opponent']
            actor=actors[label];rows=[json.loads(s) for s in (game/(role+'.jsonl')).read_text().splitlines()]
            board=FowBoard();index=0;last_queries=0
            for i,frame in enumerate(replay['frames'][1:]):
                if board.turn==seat:
                    row=rows[index];index+=1
                    assert row['ply']==i and row['move']==frame['move']
                    assert observation(board,seat)==replay['frames'][i][side]
                    assert chess.Move.from_uci(row['move']) in fow_moves(board)
                    assert row['snapshot']['digest']==row['digest'] and row['snapshot']['endpoint']==row['endpoint']==i
                    actor['decisions']+=1
                    actor['emptyDecisions']+=row['currentWorlds']==0
                    actor['loggedErrors']+=bool(row['error'])
                    actor['overBudgetPlus50ms']+=row['decisionSeconds']>row['budgetSeconds']+.05
                    info=row.get('anytimeSearch') or {}
                    actor['longAtomic']+=info.get('maxAtomicSeconds',0)>.04
                    actor['uciHardKillOrRestart']+=bool(row['uci']['hardKills'] or row['uci']['restarts'])
                    queries=(row.get('selectiveChildren') or {}).get('lifetimeQueries',0)
                    if row['currentWorlds'] and row['source']=='emergency':
                        actor['nonemptyEmergencies']+=1
                        bad.append(dict(id=spec['id'],label=label,ply=i,move=row['move'],worlds=row['currentWorlds'],
                            allowance=row['budgetSeconds'],seconds=row['decisionSeconds'],error=row['error'],
                            completedPasses=row['iterations'],checked=info.get('checkedMove'),rootsSeeded=(row.get('boundedBootstrap') or {}).get('roots'),
                            descendantQueries=queries-last_queries if role=='candidate' else None))
                    if row['error'] and row['source']=='search_checkpoint':
                        actor['savedWithError']+=1
                        saved.append(dict(id=spec['id'],label=label,ply=i,error=row['error'],iterations=row['iterations'],
                            checked=info.get('checkedMove'),move=row['move'],interrupted=row['searchInterrupted'],
                            completedPolicyRetained=row['completedPolicyRetained']))
                    last_queries=queries
                board.push_uci(frame['move'])
            assert index==len(rows)
            if (role=='candidate')==(expected==0) and record['reason']=='King capturable':
                detail=final_decision(dict(spec,color=side),replay['frames'],rows[-1])
                detail['loser']=label;ends.append(detail)
    return dict(failedGate=True,attempted=8,forfeits=0,normalGames=0,scores=scores,actors=actors,
        nonemptyEmergencies=bad,savedWithErrors=saved,terminalDecisions=ends,inputs=pins)


if __name__=='__main__':
    with compute_slot('closed selective safety replay audit'):
        save(Path(sys.argv[2]),audit(Path(sys.argv[1])))
