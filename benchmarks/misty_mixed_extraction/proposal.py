"""Read-only bounded mixture proposal; not wired into any playing bot."""
import math


def propose(last, history, t_half, follow, gifts, final_opponent_values):
    if not last or not all(math.isfinite(p) and p>=0 for p in last.values()):
        raise ValueError('Finite nonempty root distribution required')
    if abs(sum(last.values())-1)>1e-6:raise ValueError('Normalized policy required')
    if not isinstance(t_half,int) or t_half<0:raise ValueError('Invalid history boundary')
    if any(not row or not all(math.isfinite(p) and 0<=p<=1 for p in row.values())
           or abs(sum(row.values())-1)>1e-6 for row in history):
        raise ValueError('Finite normalized strategy history required')
    if not follow or not (len(follow)==len(gifts)==len(final_opponent_values)):
        raise ValueError('One current value and alternate value per world required')
    if not all(math.isfinite(x) for x in [*follow,*gifts,*final_opponent_values]):
        raise ValueError('Nonfinite root-game value')
    if not all(0<=p<=1 for p in follow):raise ValueError('Invalid follow probability')
    ranked=sorted(last,key=lambda a:-last[a]);top=ranked[0]
    post=history[t_half+1:]
    stable=[a for a in ranked if a==top or (last[a]>0 and post and all(row.get(a,0)>0 for row in post))]
    margins=[g-v for g,v in zip(gifts,final_opponent_values)]
    # Literal all-exit regime, plus a fresh finite-tree value check. Neither is
    # a certificate against a best response or the actual hidden game state.
    all_exit=max(follow)==0.
    current_nonnegative=min(margins)>=-1e-12
    eligible=all_exit and current_nonnegative and bool(post)
    selected=stable[:3] if eligible else [top]
    distribution={a:last[a] for a in selected}
    distribution[top]+=sum(p for a,p in last.items() if a not in distribution)
    return dict(distribution=distribution,eligibleRegime=eligible,allExit=all_exit,
        currentMarginsNonnegative=current_nonnegative,worstCurrentMargin=min(margins),
        maxFollow=max(follow),stable=stable,postHalfSnapshots=len(post),
        alternativeMass=sum(p for a,p in distribution.items() if a!=top),
        actualGameSafetyCertified=False)


def contracts():
    last={'a':.4,'b':.3,'c':.2,'d':.1}
    hist=[last,{'a':.5,'b':0.,'c':.3,'d':.2},last]
    # Filter unstable actions first, then choose three; transfer excluded mass
    # to the top action rather than renormalizing the survivors.
    good=propose(last,hist,0,[0.,0.],[.2,.3],[.1,.2])
    assert good['distribution']=={'a':.7,'c':.2,'d':.1}
    assert good['eligibleRegime'] and abs(good['alternativeMass']-.3)<1e-12
    negative=propose(last,hist,0,[0.,0.],[.2,.3],[.3,.2])
    following=propose(last,hist,0,[0.,1e-5],[.2,.3],[.1,.2])
    empty=propose(last,hist,2,[0.,0.],[.2,.3],[.1,.2])
    for result in (negative,following,empty):assert result['distribution']=={'a':1.} and not result['eligibleRegime']
    capped=propose(last,[last]*3,0,[0.],[1.],[0.])
    assert capped['distribution']=={'a':.5,'b':.3,'c':.2}
    perm=propose(dict(reversed(list(last.items()))),hist,0,[0.,0.],[.3,.2],[.2,.1])
    assert perm['distribution']==good['distribution']
    invalid=0
    for args in [({},hist,0,[0.],[1.],[0.]),({'a':float('nan')},hist,0,[0.],[1.],[0.]),
        (last,hist,0,[],[],[]),(last,hist,0,[0.,0.],[1.],[0.]),
        (last,hist,0,[1.1],[1.],[0.]),(last,hist,0,[0.],[float('inf')],[0.]),
        (last,[{'a':float('nan')}],0,[0.],[1.],[0.]),
        (last,[{'a':.5}],0,[0.],[1.],[0.])]:
        try:propose(*args)
        except ValueError:invalid+=1
        else:raise AssertionError('Invalid proposal accepted')
    return dict(passed=True,stableBeforeCap=True,massTransferredToTop=True,
        emptyHistoryRefuses=True,negativeMarginRefuses=True,nonzeroFollowRefuses=True,
        worldPermutationInvariant=True,invalidInputsRejected=invalid)
