"""Prior/packaged-gadget contract, checked against exact finite-game optima."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import signal
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from benchmarks.compute_slot import compute_slot
from research.resolve_prior import build_prior


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact(payoffs, gifts, alpha):
    # Our two-action mixture p has per-world value p*A[0] + (1-p)*A[1].
    # The opponent chooses follow/exit independently after seeing the world.
    # The resulting piecewise-linear concave objective can peak only at an
    # endpoint or one of the follow/exit indifference breakpoints.
    locations = [0., 1.]
    for j in range(len(alpha)):
        delta = payoffs[0,j]-payoffs[1,j]
        if delta != 0:
            p = (-gifts[j]-payoffs[1,j])/delta
            if 0 < p < 1:
                locations.append(float(p))
    def value(p):
        return float(np.dot(alpha, np.minimum(p*payoffs[0]+(1-p)*payoffs[1], -gifts)))
    return max(value(p) for p in locations), value, locations


def run(plan, output):
    with zipfile.ZipFile(ROOT/plan['archive']) as archive:
        source = archive.read(plan['gadgetMember'])
    assert hashlib.sha256(source).hexdigest() == plan['gadgetSha256']
    namespace = {'__name__':'frozen_prior_contract_gadget'}
    exec(compile(source, plan['gadgetMember'], 'exec'), namespace)
    Gadget = namespace['ResolveGadget']
    rng = np.random.default_rng(plan['seed'])
    a,b,c = [bytes([x])+bytes(63) for x in (1,2,3)]
    roots = ('a-right1','a-right2','b','c')
    placements = (a,a,b,c)
    scores = {a: math.log(.6), b:math.log(.3), c:math.log(.1)}
    prior = build_prior(roots, placements, scores, endpoint='current',scored_endpoint='current')
    assert np.allclose(prior.alpha, [.275,.275,.275,.175],rtol=0,atol=1e-15)
    full_uniform = build_prior(roots,placements,scores,endpoint='current',scored_endpoint='current',uniform_fraction=1)
    assert full_uniform.alpha == (.25,)*4
    default_gadget, explicit_uniform = Gadget([0.]*4), Gadget([0.]*4, alpha=full_uniform.alpha)
    for _ in range(128):
        values=rng.uniform(-1,1,4)
        default_gadget.update(values);explicit_uniform.update(values)
        assert default_gadget.world_weights()==explicit_uniform.world_weights()
    orders = 0
    import itertools
    for order in itertools.permutations(range(4)):
        perm = build_prior([roots[i] for i in order],[placements[i] for i in order],scores,
                           endpoint='current',scored_endpoint='current')
        assert np.allclose(perm.alpha,[prior.alpha[i] for i in order],atol=1e-15,rtol=0)
        orders += 1
    for bad_roots,bad_endpoint in [(roots[::-1],'current'),(roots,'new')]:
        try: prior.for_roots(bad_roots,bad_endpoint)
        except ValueError: pass
        else: raise AssertionError('Stale/reordered prior admitted')
    assert prior.for_roots(roots,'current') == prior.alpha
    extreme = build_prior(('a','b'),(a,b),{a:-1e300,b:1e300},endpoint='current',scored_endpoint='current')
    assert extreme.alpha == (.25,.75)
    invalid = [dict(uniform_fraction=x) for x in (0,-.1,1.1,float('nan'),float('inf'))]
    invalid += [dict(log_scores={a:x,b:0.,c:0.}) for x in (float('nan'),float('inf'),-float('inf'))]
    invalid += [dict(roots=('a','a','b','c')),dict(scored_endpoint='wrong'),
                dict(log_scores={a:0.,b:0.}),dict(placements=(bytes([7])*64,a,b,c))]
    for delta in invalid:
        args=dict(roots=roots,placements=placements,log_scores=scores,endpoint='current',scored_endpoint='current')
        args.update(delta)
        try: build_prior(**args)
        except ValueError: pass
        else: raise AssertionError(('Invalid input admitted',delta))
    atomic = 0
    baseline = repr((roots,placements,scores,prior))
    calls=[0]
    def count(): calls[0]+=1;return 0.
    build_prior(roots,placements,scores,endpoint='current',scored_endpoint='current',deadline=1.,clock=count)
    for interrupt in range(1,calls[0]+1):
        ticks=[0]
        def clock(): ticks[0]+=1;return 2. if ticks[0]>=interrupt else 0.
        try: build_prior(roots,placements,scores,endpoint='current',scored_endpoint='current',deadline=1.,clock=clock)
        except TimeoutError: pass
        else: raise AssertionError('Partial prior committed')
        assert repr((roots,placements,scores,prior)) == baseline
        atomic += 1
    results=[]
    for case in range(plan['matrixCases']):
        alpha = np.array(prior.alpha if case%2 else full_uniform.alpha)
        payoffs = rng.uniform(-1,1,(2,4))
        gifts = rng.uniform(-.8,.8,4)
        if case == 0: payoffs=np.ones((2,4));gifts=np.zeros(4)
        if case == 1: payoffs=-np.ones((2,4));gifts=np.zeros(4)
        optimum, objective, knots = exact(payoffs,gifts,alpha)
        gadget=Gadget(gifts,alpha=alpha)
        regrets=np.zeros(2);averaged=np.zeros(2)
        for step in range(plan['iterations']):
            strategy=regrets/regrets.sum() if regrets.sum()>0 else np.array([.5,.5])
            # The unmodified packaged opponent gadget is optimized, rather than
            # replacing its follow probabilities with learned root likelihoods.
            gadget.update(-np.dot(strategy,payoffs))
            weights=np.array(gadget.world_weights())
            assert np.allclose(weights,alpha*np.array(gadget.follow_probs()),rtol=0,atol=1e-15)
            utilities=np.dot(payoffs,weights)
            regrets=np.maximum(0.,regrets+utilities-np.dot(strategy,utilities))
            averaged+=strategy
        played=averaged/plan['iterations']
        if case == 0: assert gadget.world_weights()==[0.]*4
        if case == 1: assert np.array_equal(gadget.world_weights(),alpha)
        gap=optimum-objective(played[0])
        assert -1e-12<=gap<=plan['maximumExactGap'],(case,gap)
        results.append(dict(case=case,exactOptimum=optimum,averagedValue=objective(played[0]),gap=gap,
                            mixture=played.tolist(),breakpoints=knots))
    return dict(passed=True,matrixCases=results,maximumExactGap=max(r['gap'] for r in results),
                permutationCases=orders,invalidInputsRejected=len(invalid),atomicInterruptions=atomic,
                exactDuplicateMassPassed=True,rootEndpointBindingPassed=True,
                uniformGadgetParityUpdates=128,allExitAndAllFollowPassed=True,
                frozenGadgetUsed=True,modelUsed=False,botIntegrated=False,strengthEvidence=False,
                defaultChanged=False,trainingGateChanged=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=json.loads(args.plan.read_text());output=ROOT/plan['output'];output.mkdir(exist_ok=False)
    started=time.monotonic()
    with compute_slot(plan['id']):
        signal.signal(signal.SIGALRM,lambda *_: (_ for _ in ()).throw(TimeoutError('Prior contract wall budget')))
        signal.alarm(plan['resources']['wallSeconds'])
        for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
        (output/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
        try:
            result=run(plan,output)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started)
            (output/'review.json').write_text(json.dumps(result,indent=2)+'\n')
            print(json.dumps({k:v for k,v in result.items() if k!='matrixCases'},indent=2))
        except BaseException as error:
            (output/'failure.json').write_text(json.dumps(dict(error=repr(error),seconds=time.monotonic()-started),indent=2)+'\n')
            raise
