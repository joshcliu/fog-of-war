import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from run_coverage_value_study import screen_passed,select_variant,confirmation_passed,paired_interval


def result(points=15,games=24,clean=True,fallbacks=0):
    return {'complete':True,'games':games,'points':points,'clean':clean,'candidateForfeits':0,'candidateFallbacks':fallbacks}


class SelectionTests(unittest.TestCase):
    def test_completed_screen_and_safety_are_required(self):
        self.assertTrue(screen_passed(result()))
        self.assertFalse(screen_passed(result(14.5)))
        self.assertFalse(screen_passed(result(20,23)))
        self.assertFalse(screen_passed(result(clean=False)))

    def test_selection_uses_declared_ties(self):
        variants=[{'id':'a'},{'id':'b'},{'id':'c'}]
        screens={'a':result(16,fallbacks=4),'b':result(16,fallbacks=3),'c':result(15,fallbacks=0)}
        self.assertEqual(select_variant(variants,screens)['id'],'b')
        screens['b']['candidateFallbacks']=4
        self.assertEqual(select_variant(variants,screens)['id'],'a')
        self.assertIsNone(select_variant(variants,{v['id']:result(14) for v in variants}))

    def test_confirmation_needs_points_interval_and_clean_complete(self):
        self.assertTrue(confirmation_passed(result(60,100),[.51,.7]))
        for r,interval in [(result(59.5,100),[.52,.7]),(result(65,100),[.5,.8]),
                           (result(65,100,False),[.55,.8]),(result(65,99),[.55,.8]),(result(100,100),None)]:
            self.assertFalse(confirmation_passed(r,interval))

    def test_interval_clusters_colors_and_rejects_incomplete_pairs(self):
        records=[{'seed':i,'color':c,'score':float(i<35)} for i in range(50) for c in ('white','black')]
        low,high=paired_interval(records)
        self.assertLess(low,.7);self.assertGreater(high,.7)
        with self.assertRaises(ValueError):paired_interval(records[:-1])


if __name__=='__main__':unittest.main()
