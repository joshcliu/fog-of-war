"""Fixed-model, held-out rule-opponent diagnostics without a game clock.

Both actors receive private events only. These inexpensive games measure learning
signal, not arena strength or timing. Every allocated seed/color must finish;
cutoffs and exceptions retain partial evidence and fail the batch.
"""
import hashlib
import time

import numpy as np
import torch

from .environment import Environment
from .episodes import BatchAborted, state_digest
from .private import pad_actions


def rule_choice(event, rng, style):
    if style not in ('uniform', 'capture'):
        raise ValueError('Unknown held-out opponent')
    if not event.own_turn or not event.moves:
        raise ValueError('Opponent requires a private decision event')
    candidates=np.arange(len(event.moves))
    if style=='capture':
        planes=event.features.reshape(-1,64)
        score=[]
        for origin,target,promotion in event.actions:
            value=float(np.dot(planes[6:12,target],[1.,3.,3.,5.,9.,100.]))
            # A legal pawn diagonal to a visibly empty square is en passant.
            if planes[0,origin] and origin%8!=target%8 and not planes[:12,target].any():
                value=1.
            # Promotion value is privately known, independent of hidden boards.
            value+=(0.,8.,4.,2.,2.)[promotion]
            score.append(value)
        best=max(score)
        if best>0: candidates=np.flatnonzero(np.asarray(score)==best)
    return int(rng.choice(candidates))


@torch.no_grad()
def evaluate_rules(model, seeds, style, device, max_plies, wall_seconds):
    if not seeds or len(seeds)!=len(set(seeds)) or max_plies<1 or wall_seconds<=0:
        raise ValueError('Invalid evaluation allocation')
    if style not in ('uniform','capture'): raise ValueError('Unknown opponent')
    model.eval(); before=state_digest(model); started=time.monotonic()
    specs=[(seed,side) for seed in seeds for side in (True,False)]
    envs=[Environment() for _ in specs]; hidden=model.initial_state(len(specs),device)
    # Independent streams by role/color; no training RNG or truth reaches either.
    candidate_rng=[np.random.default_rng(np.random.SeedSequence([s,int(c),0])) for s,c in specs]
    opponent_rng=[np.random.default_rng(np.random.SeedSequence([s,int(c),1])) for s,c in specs]
    private_hashes=[hashlib.sha256() for _ in specs]
    decisions=[[] for _ in specs]; completed={}; active=list(range(len(specs)))
    def partial():
        return {'modelDigest':before,'opponent':style,'clocked':False,
            'completed':[completed[i] for i in sorted(completed)],
            'unfinished':[{'seed':specs[i][0],'candidateWhite':specs[i][1],
                **envs[i].audit(),'candidateDecisions':decisions[i]}
                for i in active if envs[i].terminal is None],
            'elapsedSeconds':time.monotonic()-started,'strengthEvidence':False}
    try:
        while active:
            if time.monotonic()-started>wall_seconds:
                raise BatchAborted('Evaluation wall guard; retain unfinished games',partial())
            if any(len(envs[i].moves)>=max_plies for i in active):
                raise BatchAborted('Evaluation length guard; no invented draw',partial())
            own_events=[envs[i].events[specs[i][1]] for i in active]
            features=np.stack([e.features for e in own_events])
            updated,spatial=model.observe(torch.as_tensor(features,device=device),hidden[active])
            hidden[active]=updated
            for i,e in zip(active,own_events): private_hashes[i].update(e.features.tobytes())
            rows=[r for r,i in enumerate(active) if envs[i].side_to_move==specs[i][1]]
            choices={}
            if rows:
                events=[own_events[r] for r in rows]; actions,mask=pad_actions(events)
                logits,values=model.decision(updated[rows],spatial[rows],
                    torch.as_tensor(actions,device=device),torch.as_tensor(mask,device=device))
                probabilities=logits.softmax(-1).cpu().numpy(); values=values.cpu().numpy()
                for j,r in enumerate(rows):
                    i=active[r]; e=events[j]
                    p=probabilities[j,:len(e.moves)].astype(np.float64);p/=p.sum()
                    if not np.isfinite(p).all() or not np.isfinite(values[j]):
                        raise ValueError('Nonfinite evaluation output')
                    k=int(candidate_rng[i].choice(len(p),p=p));choices[i]=e.moves[k]
                    decisions[i].append({'ply':len(envs[i].moves),'move':choices[i],
                        'probability':float(p[k]),'value':float(values[j]),
                        'privateHistorySha256':private_hashes[i].hexdigest()})
                    private_hashes[i].update(choices[i].encode())
            remaining=[]
            for i in active:
                env=envs[i]; side=specs[i][1]
                if i in choices: move=choices[i]
                else:
                    event=env.events[not side]
                    move=event.moves[rule_choice(event,opponent_rng[i],style)]
                _,rewards=env.step(move)
                if env.terminal is None: remaining.append(i)
                else:
                    completed[i]={'seed':specs[i][0],'candidateWhite':side,
                        'candidatePoints':(rewards[side]+1)/2,'candidateDecisions':decisions[i],**env.audit()}
            active=remaining
        if state_digest(model)!=before: raise ValueError('Evaluation model changed')
    except BatchAborted: raise
    except BaseException as error: raise BatchAborted(repr(error),partial()) from error
    games=[completed[i] for i in range(len(specs))]
    return {'modelDigest':before,'opponent':style,'games':games,'allAllocatedGamesFinished':True,
        'points':sum(g['candidatePoints'] for g in games),'gameCount':len(games),
        'pairedPoints':[(games[i]['candidatePoints']+games[i+1]['candidatePoints'])/2
                        for i in range(0,len(games),2)],
        'elapsedSeconds':time.monotonic()-started,'clocked':False,
        'strengthEvidence':False,'purpose':'held-out learning signal only'}
