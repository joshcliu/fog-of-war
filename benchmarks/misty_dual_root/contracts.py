"""Independent arithmetic and analytically soluble root games."""
import math


def close(a, b):
    assert len(a) == len(b) and all(abs(x-y) < 1e-12 for x, y in zip(a, b)), (a,b)


def probability(regrets):
    total = sum(regrets)
    return [r/total for r in regrets] if total else [1./len(regrets)] * len(regrets)


def contracts(parent, candidate):
    gifts, alpha = [.1, -.3, .2], [.2, .3, .5]
    g = candidate(gifts, alpha=alpha)
    # Independent vector RM+ oracle for both root layers, without sharing the
    # production learner or update methods.
    resolve = [[0., 0.] for _ in gifts]
    mm = [0.] * len(gifts)
    streams = [[.4,-.8,.7],[-.9,-.8,-.5],[.2,.1,-.4],[-.8,-.9,-.7]] * 7
    for values in streams:
        u = [v-gift for v, gift in zip(values, gifts)]
        p = probability(mm); baseline = sum(x*y for x,y in zip(p,u))
        mm = [max(0., r+value-baseline) for r,value in zip(mm,u)]
        for j, value in enumerate(values):
            pair = [value, gifts[j]]; p = probability(resolve[j])
            baseline = sum(x*y for x,y in zip(p,pair))
            resolve[j] = [max(0.,r+v-baseline) for r,v in zip(resolve[j],pair)]
        g.update(values)
        follow = [probability(r)[0] for r in resolve]; pmax = max(follow)
        expected = [pmax*a*p+(1-pmax)*q for a,p,q in zip(alpha,follow,probability(mm))]
        close(g.follow_probs(),follow);close(g.maxmargin_regrets,mm);close(g.world_weights(),expected)
        assert 0 < sum(expected) <= 1.+1e-12
    before = (g.maxmargin_regrets[:], g._regret_follow[:], g._regret_exit[:], g.updates)
    for invalid in ([1.], [0.,float('nan'),0.], [0.,float('inf'),0.]):
        try:g.update(invalid)
        except ValueError:pass
        else:raise AssertionError('Invalid update accepted')
        assert before == (g.maxmargin_regrets,g._regret_follow,g._regret_exit,g.updates)
    # Permuting worlds must only permute weights, including a nonuniform prior.
    perm = [2,0,1]; a = candidate(gifts,alpha=alpha)
    b = candidate([gifts[i] for i in perm],alpha=[alpha[i] for i in perm])
    for values in streams:
        a.update(values);b.update([values[i] for i in perm])
        close([a.world_weights()[i] for i in perm],b.world_weights())
    for values, expected in [([1.,1.],[.5,.5]), ([-1.,-1.],[.5,.5])]:
        x = candidate([0.,0.]);x.update(values);close(x.world_weights(),expected)
    fresh = candidate(gifts,alpha=alpha)
    assert fresh.updates == 0 and fresh.maxmargin_regrets == [0.]*3
    return dict(passed=True,oracleSteps=len(streams),permutationSteps=len(streams),
        invalidUpdatesAtomic=True,endpointBlendCases=2,freshStateClean=True)


def game(learner, matrix, rounds):
    gadget = learner([0.,0.])
    regrets = [1.,0.]
    average = [0.,0.]
    last = None
    for t in range(rounds):
        p = probability(regrets)
        values = [sum(p[a]*matrix[a][j] for a in range(2)) for j in range(2)]
        gadget.update([-v for v in values])
        weights = gadget.world_weights()
        action_values = [sum(weights[j]*matrix[a][j] for j in range(2)) for a in range(2)]
        baseline = sum(p[a]*action_values[a] for a in range(2))
        regrets = [max(0.,r+v-baseline) for r,v in zip(regrets,action_values)]
        if t >= rounds//2:
            average = [x+y for x,y in zip(average,p)]
        last = weights
    average = [v/(rounds-rounds//2) for v in average]
    values = [sum(average[a]*matrix[a][j] for a in range(2)) for j in range(2)]
    return dict(policy=average,worldValues=values,worstMargin=min(values),
        resolveObjective=sum(min(v,0.) for v in values)/2,lastWeights=last)


def mechanism(parent,candidate,rounds):
    safe = [[.8,.2],[.2,.8]]
    unsafe = [[.4,-.6],[-.2,.2]]
    old = game(parent,safe,rounds);new = game(candidate,safe,rounds)
    control = game(parent,unsafe,rounds);robust = game(candidate,unsafe,rounds)
    # Exact safe optimum = 0.5 at a 50/50 mix; exact Resolve optimum for the
    # infeasible game = -0.025 at p(first action)=0.25.
    assert old['worstMargin'] <= .21
    assert .5-new['worstMargin'] <= .01
    assert -.025-robust['resolveObjective'] <= .01
    assert robust['resolveObjective'] >= control['resolveObjective']-.01
    return dict(passed=True,rounds=rounds,safeParent=old,safeDual=new,
        unsafeResolveControl=control,unsafeDual=robust,newGames=0,strengthEvidence=False)
