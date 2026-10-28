import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from sketch5_fixed_work import gate,untimed


def blocks():
    return [{'id':str(i),'conditions':{str(n):{'elapsedSeconds':4/n,
        'rows':[{'metrics':{'searchSeconds':1.,'move':'e2e4','iterations':138,
                            'prefix':[{'searchSeconds':.2,'strategy':{'e2e4':1.}}]}} for _ in range(4)]}
        for n in (1,2,4)}} for i in range(12)]


class FixedWorkGateTests(unittest.TestCase):
    def test_exact_parity_and_speedup_pass(self):
        self.assertTrue(all(v['passed'] for v in gate(blocks()).values()))

    def test_changed_move_or_value_fails(self):
        data=blocks();data[0]['conditions']['4']['rows'][0]['metrics']['move']='d2d4'
        self.assertFalse(gate(data)['4']['passed'])
        data=blocks();data[0]['conditions']['2']['rows'][0]['metrics']['prefix'][0]['strategy']['e2e4']=.9
        self.assertFalse(gate(data)['2']['passed'])

    def test_slow_work_cannot_pass(self):
        data=blocks()
        for b in data:
            for r in b['conditions']['4']['rows']:r['metrics']['searchSeconds']=1.4
        self.assertFalse(gate(data)['4']['passed'])

    def test_only_timing_fields_are_excluded(self):
        self.assertEqual(untimed({'searchSeconds':1,'prefix':[{'searchSeconds':2,'move':'e2e4'}]}),
                         {'prefix':[{'move':'e2e4'}]})
        self.assertFalse(any(x['passed'] for x in gate(blocks()[:-1]).values()))


if __name__=='__main__':unittest.main()
