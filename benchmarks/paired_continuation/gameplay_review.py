"""Private-perspective descriptions of sealed continuation games, after decisions.

All seeds remain in the table. Detailed examples are the first seed of each
distinct terminal outcome for each action, never a training or selection gate.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.public_prior_games.gameplay_review import material, threats
from referee import FowBoard, fow_moves, observation, position_key
import chess


def read(path): return json.loads(path.read_text())


def inspect(plan, index):
    case=plan['cases'][index];out=ROOT/plan['output'];side=case['side']=='white'
    replay=read(ROOT/case['replay']);board=FowBoard()
    for frame in replay['frames'][1:case['ply']+1]: board.push_uci(frame['move'])
    assert observation(board,side)==replay['frames'][case['ply']][case['side']]
    parent=dict(privateView=observation(board,side),material=material(board,side),
        moves={a:dict(ownPiece=board.piece_at(chess.parse_square(a[:2])).symbol(),
            destinationObserved=observation(board,side)[chess.parse_square(a[2:4])],
            actualKingCaptureReplies=threats(board,a,side)) for a in case['actions']})
    rows=[];examples=[];seen=set()
    for j,seed in enumerate(case['rolloutSeeds']):
        for k,action in enumerate(case['actions']):
            label=f'rollout-{index}-{j}-{k}';result=read(out/label/'result.json')
            assert result['passed']
            b=board.copy();boards={case['ply']:b.copy()}
            for frame in result['frames'][1:]:
                b.push_uci(frame['move']);boards[frame['ply']]=b.copy()
            turns=result['turns'];own=[t for t in turns if t['side']==case['side']]
            rows.append(dict(label=label,action=action,seed=seed,result=result['result'],
                reason=result['reason'],plies=len(result['frames'])-1,
                finalMaterial=material(b,side),
                firstReply=turns[0]['row']['move'] if turns else None,
                firstReplyWorlds=turns[0]['row']['currentWorlds'] if turns else None,
                firstReplyIterations=turns[0]['row']['iterations'] if turns else None,
                ownSources=dict(Counter(t['row']['source'] for t in own)),
                ownEmptyDecisions=sum(t['row']['currentWorlds']==0 for t in own)))
            identity=(action,result['result'])
            if identity in seen: continue
            seen.add(identity);drops=[];exposures=[]
            frames={f['ply']:f for f in result['frames']}
            for t in own:
                n=t['ply'];r=t['row'];before=boards[n];view=observation(before,side)
                assert view==frames[n][case['side']]
                replies=threats(before,r['move'],side)
                if n+2 in boards:
                    delta=material(boards[n+2],side)-material(before,side)
                    if delta < -3:
                        reply=frames[n+2]['move'];legal_count=0
                        for fen in r['roots']:
                            root=FowBoard(fen);root.push_uci(r['move'])
                            legal_count += reply in {m.uci() for m in fow_moves(root)}
                        drops.append(dict(ply=n,move=r['move'],reply=reply,materialDelta=delta,
                            privateView=view,roots=len(r['roots']),actualReplyLegalInRoots=legal_count,
                            worlds=r['currentWorlds'],source=r['source'],guards=r['guards']))
                if replies:
                    roots=[FowBoard(fen) for fen in r['roots']];guard=r.get('kingGuard') or {}
                    exposures.append(dict(ply=n,move=r['move'],privateView=view,
                        actualKingCaptureReplies=replies,
                        attackerWasVisible={m[:2]:view[chess.parse_square(m[:2])]!='?' for m in replies},
                        actualEscapes=[m.uci() for m in fow_moves(before) if not threats(before,m.uci(),side)],
                        material=material(before,side),worlds=r['currentWorlds'],roots=len(roots),
                        trueBoardInRoots=any(position_key(root)==position_key(before) for root in roots),
                        riskRepresentedRoots=sum(bool(threats(root,r['move'],side)) for root in roots),
                        independentGuardCount=guard.get('counts',{}).get(r['move']),
                        kingGuardChanged=guard.get('changed'),kingGuardInput=guard.get('input'),
                        kingGuardOutput=guard.get('output'),guards=r['guards'],
                        iterations=r['iterations'],source=r['source']))
            examples.append(dict(label=label,result=result['result'],action=action,
                firstResponse=rows[-1]['firstReply'],materialDrops=drops,kingExposures=exposures,
                initialMoves=[dict(ply=f['ply'],move=f['move']) for f in result['frames'][1:9]]))
    return dict(case=case['id'],side=case['side'],ply=case['ply'],parent=parent,
        allBranches=rows,examples=examples,truthOnlyPostDecision=True,
        sampleCountsAreNotPosteriorProbabilities=True,causalClaim=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--review',type=Path,required=True);p.add_argument('--case',type=int,action='append',required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    assert read(a.review)['passed'];plan=read(a.plan)
    assert not read(ROOT/plan['output']/'terminal.json')['failed']
    result=dict(cases=[inspect(plan,i) for i in a.case],strengthEvidence=False)
    with a.output.open('x') as f: json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(cases=len(result['cases']),output=str(a.output))))


if __name__=='__main__':main()
