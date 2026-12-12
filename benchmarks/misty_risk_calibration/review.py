"""Descriptive calibration of frozen private risk tables against postgame truth.

No fitting, native engines, new games, policy integration, or strength selection.
All private tables and a fixed counterfactual rule are sealed before labels.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path): return json.loads(Path(path).read_text())


def extract(plan,out):
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    prior=read(ROOT/plan['terminalAudit'])
    assert prior['passed'] and prior['terminalVerified'] and prior['games']==96
    cohort=read(ROOT/plan['cohortProtocol']);base=ROOT/cohort['output']
    progress=read(base/'progress.json')
    assert progress['status'].startswith('complete;') and len(progress['attempts'])==96
    attempts=[a for a in progress['attempts'] if a['stage']=='screen']
    assert len(attempts)==72 and all(a['status']=='completed' and a['returncode']==0 for a in attempts)
    rows=[];excluded=Counter();decisions=0;game_inputs=[]
    for a in attempts:
        arm,seed,color=(a[k] for k in ('arm','seed','color'))
        game_id=f'screen-{arm}-{seed}-{color}';folder=base/'matches'/game_id/'game';stem=f'{seed}-{color}'
        replay=read(folder/(stem+'.json'))
        game_inputs.append(dict(id=game_id,arm=arm,seed=seed,color=color,replay=str((folder/(stem+'.json')).relative_to(ROOT))))
        for role,side,suffix in [('candidate',color,'-metrics.jsonl'),('parent','white' if color=='black' else 'black','-opponent-metrics.jsonl')]:
            metrics=[json.loads(line) for line in (folder/(stem+suffix)).read_text().splitlines()]
            history=PrivateHistory(side=='white');last=-1
            for m in metrics:
                decisions+=1
                while last<m['ply']:
                    last+=1;history.accept(replay['frames'][last][side])
                audit_decision(m,history.current,side)
                guard=m['kingGuard']
                if not guard or not guard['completed']:
                    excluded[role+':'+m['source']]+=1;continue
                assert m['source'] in ('search','search_checkpoint')
                counts=guard['counts'];values=guard['values'];legal={v.uci() for v in history.legal_moves()}
                assert set(counts)==set(values)==legal and m['move'] in legal
                assert all(isinstance(n,int) and isinstance(k,int) and n>0 and 0<=k<=n for n,k in counts.values())
                # Fixed before opening truth: minimum sampled danger, then the
                # highest logged value, then UCI lexical order. This is only a
                # one-ply retrospective comparator, never played in a game.
                risk_only=min(legal,key=lambda u:(counts[u][1]/counts[u][0],-values[u],u))
                rows.append(dict(game=game_id,arm=arm,role=role,side=side,ply=m['ply'],chosen=m['move'],
                    riskOnly=risk_only,counts=counts,values=values,observation=history.current,
                    roots=m['roots'],currentWorlds=m['currentWorlds'],complete=m['enumerationComplete'],
                    truncated=m['truncated'],guardChanged=guard['changed'],coverage=m['snapshot']['coverage']))
    sealed=dict(games=game_inputs,decisions=decisions,excluded=dict(excluded),rows=rows,truthIncluded=False)
    save(out/'private-tables.json',sealed)
    return dict(passed=True,games=72,decisions=decisions,tables=len(rows),excluded=dict(excluded),privateSha256=sha(out/'private-tables.json'))


def bucket(p):
    if p==0: return '0'
    if p<=.01: return '(0,.01]'
    if p<=.05: return '(.01,.05]'
    if p<=.20: return '(.05,.20]'
    if p<=.50: return '(.20,.50]'
    return '(.50,1]'


def summarize(rows):
    bins=defaultdict(list)
    for r in rows:
        for m,p in r['predicted'].items():bins[bucket(p)].append((p,int(r['actual'][m])))
    chosen_zero=[r for r in rows if r['predicted'][r['chosen']]==0]
    game_brier=defaultdict(list)
    for r in rows: game_brier[r['game']].append(sum((p-int(r['actual'][m]))**2 for m,p in r['predicted'].items())/len(r['predicted']))
    return dict(tables=len(rows),games=len(game_brier),
        allActionBins={b:dict(actions=len(v),meanEstimate=sum(p for p,y in v)/len(v),actualDanger=sum(y for p,y in v),
            empiricalDangerRate=sum(y for p,y in v)/len(v)) for b,v in bins.items()},
        equalGameAllActionBrier=statistics.mean(statistics.mean(v) for v in game_brier.values()) if rows else None,
        chosenExposures=sum(r['actual'][r['chosen']] for r in rows),
        zeroEstimateChosen=len(chosen_zero),zeroEstimateChosenExposures=sum(r['actual'][r['chosen']] for r in chosen_zero),
        riskOnlyChanges=sum(r['chosen']!=r['riskOnly'] for r in rows),
        riskOnlyExposureAvoided=sum(r['actual'][r['chosen']] and not r['actual'][r['riskOnly']] for r in rows),
        riskOnlyExposureIntroduced=sum(not r['actual'][r['chosen']] and r['actual'][r['riskOnly']] for r in rows),
        safeAlternativeWhenExposed=sum(r['actual'][r['chosen']] and not all(r['actual'].values()) for r in rows),
        anyZeroEstimateWhenExposed=sum(r['actual'][r['chosen']] and 0 in r['predicted'].values() for r in rows),
        rootPlacementPresentWhenExposed=sum(r['actual'][r['chosen']] and r['truthPlacementInRoots'] for r in rows))


def label(plan,out):
    import chess
    from referee import FowBoard,make_frame,fow_moves,observation
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    seal=read(out/'extraction.json');assert seal['privateSha256']==sha(out/'private-tables.json')
    private=read(out/'private-tables.json');grouped=defaultdict(dict)
    for row in private['rows']:
        assert row['ply'] not in grouped[row['game']]
        grouped[row['game']][row['ply']]=row
    rows=[]
    for entry in private['games']:
        replay=read(ROOT/entry['replay']);board=FowBoard()
        for frame in replay['frames']:
            if frame['ply']:board.push(chess.Move.from_uci(frame['move']))
            assert make_frame(board,frame['clocks'])['board']==frame['board']
            row=grouped[entry['id']].get(frame['ply'])
            if row is None:continue
            side=row['side']=='white'
            assert board.turn==side and observation(board,side)==row['observation']
            assert set(row['counts'])=={m.uci() for m in fow_moves(board)}
            actual={m:risk(board,m,side) for m in row['counts']};assert all(isinstance(v,bool) for v in actual.values())
            assert replay['frames'][frame['ply']+1]['move']==row['chosen']
            if actual[row['chosen']]:
                assert frame['ply']==len(replay['frames'])-2 and replay['reason']=='King capturable'
                assert replay['result']==('0-1' if side else '1-0')
            roots=[FowBoard(fen) for fen in row['roots']]
            rows.append(dict(game=row['game'],arm=row['arm'],role=row['role'],side=row['side'],ply=row['ply'],
                chosen=row['chosen'],riskOnly=row['riskOnly'],actual=actual,
                predicted={m:k/n for m,(n,k) in row['counts'].items()},
                currentWorlds=row['currentWorlds'],complete=row['complete'],truncated=row['truncated'],coverage=row['coverage'],
                truthPlacementInRoots=any(b.board_fen()==board.board_fen() for b in roots)))
    assert len(rows)==seal['tables']
    save(out/'postgame-labels.json',dict(privateSha256=seal['privateSha256'],rows=rows))
    groups={role:summarize([r for r in rows if r['role']==role]) for role in ('candidate','parent')}
    byarm={arm:{role:summarize([r for r in rows if r['role']==role and r['arm']==arm]) for role in ('candidate','parent')}
        for arm in ('early','shield','captor')}
    result=dict(passed=True,games=72,decisions=seal['decisions'],tables=len(rows),excluded=seal['excluded'],groups=groups,byArm=byarm,
        privateSha256=seal['privateSha256'],labelSha256=sha(out/'postgame-labels.json'),newGames=0,modelFitted=False,strengthEvidence=False,
        limitations='Historical on-policy states, dependent moves/actions, and censored trajectories. Risk counts are support frequencies, not calibrated posteriors. '
        'No confidence intervals or statistical independence claim. Risk-only comparator changes one move without simulating subsequent play; '
        'avoiding immediate exposure does not prove a win or improved strength. Absence from sampled roots does not prove absence from the main belief.')
    save(out/'audit.json',result)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--stage',choices=('extract','label'))
    a=p.parse_args();plan=read(a.plan);out=ROOT/plan['output']
    if a.stage=='extract':save(out/'extraction.json',extract(plan,out));return
    if a.stage=='label':label(plan,out);return
    with locked_job(a.plan) as job:
        for stage in ('extract','label'):
            job.run(stage,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--stage',stage],plan['processSeconds'])


if __name__=='__main__':main()
