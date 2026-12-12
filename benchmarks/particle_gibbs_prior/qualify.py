"""Modeled-target audit, exact small chess posterior and pause/resume checks."""
from collections import Counter
import math

from benchmarks.history_particles.contracts import record
from benchmarks.history_particles.guidance_review import DirectScorer
from benchmarks.particle_gibbs.qualify import finish
from benchmarks.particle_gibbs_prior.reference import Auditor, enumerate_uniform
from research.history_particles import Query
from research.history_expert_prior import ExpertPrior
from research.particle_gibbs import ChessModel, Sweep
from research.particle_gibbs_prior import ModeledChess


def run(plan,root):
    library=root/plan['library'];rows=[];exact=[]
    fixtures=[(False,['a2a3']),
        (True,['a2a3','b8c6','a3a4','c6b8']),
        (True,['e2e4','a7a6','e4e5','d7d5','e5d6']),
        (False,['g1f3','a7a6','g2g3','a6a5','f1g2','b7b6','e1g1'])]
    for i,(side,actions) in enumerate(fixtures):
        private=record(actions,side);query=Query.from_private(private)
        seed=plan['contractSeed']+i
        old=Sweep(ChessModel(query,library),actions,8,'pgas',seed)
        off=Sweep(ModeledChess(query,library),actions,8,'pgas',seed)
        assert finish(old,100000)==finish(off,1)
        for mi,path in enumerate(plan['models']):
            prior=ExpertPrior(root/path);scorer=DirectScorer(root/path);auditor=Auditor(private,scorer)
            full=Sweep(ModeledChess(query,library,prior=prior),actions,8,'pgas',seed+mi*100)
            a=finish(full,100000);auditor.check(a['actions'],a)
            prior.reset_cache()
            sliced=Sweep(ModeledChess(query,library,prior=prior),actions,8,'pgas',seed+mi*100)
            sliced.advance(0.);assert sliced.result is None and sliced.operations==0
            b=finish(sliced,1);assert a==b
            rows.append(dict(fixture=i,model=mi,output=a,pausedEqualsFull=True))
    for i,private in enumerate([record(['a2a3'],False),record(['a2a3','b7b6'],True)]):
        support=enumerate_uniform(private);assert 2<=len(support)<=400
        for mi,path in enumerate(plan['models']):
            scorer=DirectScorer(root/path);auditor=Auditor(private,scorer)
            logmass={path:auditor.check(path)['logTarget'] for path in support}
            top=max(logmass.values());mass={path:math.exp(v-top) for path,v in logmass.items()}
            total=math.fsum(mass.values());mass={path:v/total for path,v in mass.items()}
            prior=ExpertPrior(root/path);model=ModeledChess(Query.from_private(private),library,prior=prior)
            current=support[0];counts=Counter()
            for k in range(plan['posteriorSweeps']):
                engine=Sweep(model,current,8,'pgas',plan['posteriorSeed']+i*100000+mi*10000+k)
                value=finish(engine,100000);current=tuple(value['actions']);assert current in mass
                auditor.check(current,value);counts[current]+=1
            tv=.5*math.fsum(abs(counts[path]/plan['posteriorSweeps']-p) for path,p in mass.items())
            assert tv<plan['posteriorTvLimit'],(i,mi,tv)
            exact.append(dict(fixture=i,model=mi,support=len(support),draws=plan['posteriorSweeps'],
                totalVariation=tv,probabilities={' '.join(k):v for k,v in mass.items()},
                counts={' '.join(k):v for k,v in counts.items()}))
    return dict(passed=True,fixtures=rows,exactPosteriors=exact,offParity=True,
        inheritedKernel='Full non-Markov transition matrices qualified in particle-gibbs V1',
        noPlayingIntegration=True)
