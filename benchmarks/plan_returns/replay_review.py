"""Inspect full-game losses and verify the first divergence at matched private positions."""
import json
from collections import Counter
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.plan_returns.rank_mass import MixedPlan,transfer
from benchmarks.selfplay_foundation.audit_training import loss_evidence
from benchmarks.submission_composition.study import read,save,sha
from research.full_menu_player import Player
from research.private_action_returns import History
from research.terminal_plan_player import distribution,load


def records(path):
    return {(v['pair'],v['white']):v for v in (json.loads(s) for s in path.open())}


def terminal_review(folder,names):
    summaries={}
    illustrations=[]
    for name in names:
        for opp in ('imitation','factored'):
            rows=records(folder/f'eval-{name}-{opp}.jsonl')
            counts=Counter()
            for (pair,white),r in rows.items():
                if r['points']!=0 or r['reason']!='King capturable':
                    continue
                board=FowBoard()
                for move in r['moves'][:-1]:board.push_uci(move)
                before=board.copy(stack=False)
                action=board.parse_uci(r['moves'][-1])
                assert board.turn==white
                board.push(action)
                evidence=loss_evidence(before,action,board,white)
                counts['kingLosses']+=1
                counts['allAttackersHidden']+=int(not evidence['captorVisibleBeforeDecision'])
                counts['actualEscapeExisted']+=bool(evidence['postDecisionTruthKingSafeAlternatives'])
                counts['privatelyCertifiedCapture']+=bool(evidence['attackCertifiedByPrivateViewAfterOwnMove'])
                if name==names[1] and opp=='factored' and not evidence['captorVisibleBeforeDecision'] and evidence['postDecisionTruthKingSafeAlternatives']:
                    illustrations.append(dict(pair=pair,white=white,ply=len(r['moves'])-1,finalMove=action.uci(),
                       attackers={sq:board.piece_at(__import__('chess').parse_square(sq)).symbol() for sq in evidence['actualAttackers']},
                       privateView=evidence['privateObservation'],truthSafe=evidence['postDecisionTruthKingSafeAlternatives']))
            summaries[name+' vs '+opp]=dict(counts)
    illustrations.sort(key=lambda x:(x['ply'],x['pair'],x['white']))
    return summaries,illustrations[len(illustrations)//2] if illustrations else None


def first_change(old,new,weights,encoder):
    if old['moves']==new['moves']:return None
    stop=next(i for i,(x,y) in enumerate(zip(old['moves'],new['moves'])) if x!=y)
    board=FowBoard()
    white=old['white'];assert white==new['white'] and old['seeds']==new['seeds']
    h=History(white)
    actors=[MixedPlan(weights['old'],weights[m],np.random.default_rng(old['seeds'][0])) for m in ('old','new')]
    for ply in range(stop+1):
        h.observe(observation(board,white))
        if board.turn==white:
            moves=sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
            menu=h.menu(moves,encoder)
            state=encoder.states(h.view,h.memory[:64],True,h.ply)[0]
            selected=[a.choose(state,menu) for a in actors]
            assert moves[selected[0]].uci()==old['moves'][ply] and moves[selected[1]].uci()==new['moves'][ply]
            if ply==stop:
                k=actors[0].option
                if k!=actors[1].option:return dict(sharedOption=False,ply=ply)
                eligible=np.flatnonzero(~menu.certain)
                if not len(eligible):eligible=np.arange(len(moves))
                probs=[]
                for w in [weights['old'],weights['new']]:
                    hidden=np.maximum(0.,menu.features@w['hidden.weight'].T+w['hidden.bias'])
                    probs.append(distribution((menu.prior+hidden@w['scores.weight'][k]+w['scores.bias'][k])[eligible]))
                v=transfer(*probs);f=np.flatnonzero(eligible==selected[1])[0]
                return dict(ply=ply,sharedOption=True,white=white,option=k,old=old['moves'][ply],new=new['moves'][ply],
                            oldPoints=old['points'],newPoints=new['points'],view=h.tracker.current,rank=int(1+(probs[0]>probs[0][f]).sum()),
                            originalProbability=float(probs[0][f]),transferredProbability=float(v[f]),
                            originalTop=float(probs[0].max()),transferredTop=float(v.max()))
            h.tracker.record_move(moves[selected[0]])
        board.push_uci(old['moves'][ply])
    raise AssertionError('First divergence belonged to the common opponent')


def main():
    s=ROOT/'results/local-terminal-plan-selfplay-2026-11-16-v1'
    r=ROOT/'results/local-terminal-plan-rank-mass-2026-11-16-v1'
    p=read(r/'protocol.json');weights={k:load(ROOT/p[k]) for k in ('old','new')}
    encoder=Player(ROOT/p['encoder'])
    names=['imitation']+[str(i) for i in read(s/'protocol.json')['seeds']]
    losses,example=terminal_review(s,names)
    changes=[]
    for opp in p['defenders']:
        a=records(r/f'old_old-{opp}.jsonl');b=records(r/f'old_new-{opp}.jsonl')
        for (pair,white),row in a.items():
            ch=first_change(row,b[pair,white],weights,encoder)
            if ch:changes.append(dict(defender=opp,pair=pair,**ch))
    same=[x for x in changes if x['sharedOption']]
    pool=sorted([x for x in same if x['ply']>=6 and x['oldPoints']<x['newPoints'] and x['transferredProbability']>x['originalProbability']],
                key=lambda x:(x['ply'],x['pair'],x['defender'],x['white']))
    result=dict(losses=losses,medianHiddenLoss=example,sharedStartingDivergences=len(changes),
                sameOptionAtDivergence=len(same),meanOriginalTop=float(np.mean([x['originalTop'] for x in same])),
                meanTransferredTop=float(np.mean([x['transferredTop'] for x in same])),
                medianBeneficialExample=pool[len(pool)//2] if pool else None,
                selection='Median by ply among post-opening common-option first divergences where the concentrated move gained probability and the eventual score improved. Later decisions can also change the outcome.',
                sources={str(f.relative_to(ROOT)):sha(f) for f in list(s.glob('eval*.jsonl'))+list(r.glob('*.jsonl'))})
    save(r/'reviewed-replays.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='sources'}))


if __name__=='__main__':
    with compute_slot('analyze policy game losses and changes in move concentration'):main()
