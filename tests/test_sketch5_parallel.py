"""Gate regressions: equal work passes, lost work/fallbacks cannot pass."""
import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'benchmarks'))
from sketch5_parallel import micro_report,LANES


def fixture_blocks():
    blocks=[]
    for i in range(24):
        blocks.append({'id':str(i),'config':('incumbent-depth1','candidate-clock-depth')[i%2],
            'conditions':{str(n):{'elapsed':4/n,'rows':[{'latency':1,'failure':None,
                'metrics':{'expansions':1000,'iterations':10000,'fallback':False}} for _ in range(4)]}
                for n in (1,2,4)}})
    return blocks


class ParallelGateTests(unittest.TestCase):
    def test_equal_work_and_real_speedup_pass(self):
        self.assertTrue(all(row['passed'] for row in micro_report(fixture_blocks()).values()))

    def test_lost_work_rejected_despite_wall_time_speedup(self):
        blocks=fixture_blocks()
        for block in blocks:
            for row in block['conditions']['4']['rows']:row['metrics']['expansions']=600
        report=micro_report(blocks)
        self.assertFalse(report['4']['passed']);self.assertTrue(report['2']['passed'])

    def test_failure_or_incomplete_blocks_cannot_pass(self):
        blocks=fixture_blocks();blocks[0]['conditions']['2']['rows'][0]['metrics']['fallback']=True
        self.assertFalse(micro_report(blocks)['2']['passed'])
        self.assertFalse(any(row['passed'] for row in micro_report(blocks[:-1]).values()))

    def test_lanes_do_not_share_smt_siblings(self):
        self.assertEqual(len({cpu for lane in LANES for cpu in lane}),16)
        self.assertTrue(all(b-a==128 for lane in LANES for a,b in zip(lane[:2],lane[2:])))


if __name__=='__main__':unittest.main()
