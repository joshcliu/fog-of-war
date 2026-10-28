import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from modeled_belief_budget.audit import ARMS,comparison,summarize,audit_live_metrics

class ModelBudgetAuditTests(unittest.TestCase):
    def cohort(self):
        cases=[]
        for i in range(48):
            rows=[];turns=[]
            for j in range(2):
                r={'family':80001+i//4,'valid':True,'states':1000,'trueInSharedSupport':True,'I':{'hit':.2}}
                for arm in ARMS:r[arm]={'hit':.5 if arm=='L250' else .2,'present':1. if arm=='L250' else .5}
                rows.append(r);t={}
                for arm in ARMS:
                    for rep in range(4):t[f'{arm}-{rep}']={'modelAttempted':True,'modelAborted':False,'modelSkipped':False,'modelValid':True,
                        'modelSeeded':False,'modelWorkSeconds':.01,'modelAllowanceSeconds':.25,'modelDeadlineOverrunSeconds':0}
                turns.append(t)
            cases.append({'rows':rows,'turns':turns})
        return cases
    def test_family_not_move_weighting(self):
        rows=[{'family':80001,'a':{'hit':1},'b':{'hit':0}}]*100
        rows += [{'family':80002,'a':{'hit':0},'b':{'hit':0}}]
        self.assertAlmostEqual(comparison(rows,'a','b')['mean'],1/12)
    def test_complete_and_capacity_and_runtime_required(self):
        good=self.cohort();self.assertTrue(summarize(good,True)['passesGate'])
        self.assertFalse(summarize(good,False)['passesGate'])
        self.assertFalse(summarize(good[:-1],True)['passesGate'])
        low=copy.deepcopy(good)
        for c in low:
            for r in c['rows']:r['L250']['present']=r['S250']['present']
        self.assertFalse(summarize(low,True)['passesGate'])
        slow=copy.deepcopy(good)
        for c in slow:
            for t in c['turns']:
                for rep in range(4):t[f'L250-{rep}']['modelWorkSeconds']=.11
        self.assertFalse(summarize(slow,True)['passesGate'])
    def test_invalid_queries_and_aborts_not_dropped(self):
        cases=self.cohort()
        for c in cases:
            c['rows'][0]['valid']=False
            for t in c['turns']:
                for rep in range(4):t[f'L250-{rep}']['modelAborted']=True
        r=summarize(cases,True)
        self.assertEqual(r['referenceValidFraction'],.5);self.assertEqual(r['runtime']['L250']['abortRate'],1)
        self.assertFalse(r['passesGate'])
    def test_live_clock_rejection(self):
        m=dict(budgetModel=True,modelParticles=4096,modelCapSeconds=.25,modelWorkSeconds=.01,modelAllowanceSeconds=.2,
            modelDeadlineOverrunSeconds=0,turnBudget=2,modelRecoveries=0,worldTarget=256,outerSearchSeconds=1,
            modelUniformFallback=False,modelValid=True,decisionSeconds=.8,clockAtPrompt=20)
        audit_live_metrics([m])
        for key,value in [('modelRecoveries',1),('modelWorkSeconds',.3),('modelValid',False),('outerSearchSeconds',2)]:
            with self.assertRaises(ValueError):audit_live_metrics([dict(m,**{key:value})])
