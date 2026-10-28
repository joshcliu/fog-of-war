import copy
import unittest
import chess
import numpy as np
import torch
from research.residual_attacker.policy import Memory,Policy,batch,candidate_rows,decide
from referee import FowBoard,observation


class ResidualTests(unittest.TestCase):
    def fixture(self,side=True):
        board=FowBoard();memory=Memory(side);memory.observe(observation(board,side))
        moves=sorted(m.uci() for m in memory.tracker.legal_moves())
        offer={'baseline':moves[0],'fallback':False,'rootActions':[
            {'move':m,'utility':0.,'probability':1/len(moves),'visits':1.} for m in moves]}
        return memory,offer

    def test_default_off_never_draws_rng(self):
        memory,offer=self.fixture();row=candidate_rows(offer,memory)
        index,_=decide(None,row,None,False)
        self.assertEqual(index,0)
        self.assertEqual(row['moves'][index],offer['baseline'])

    def test_nearby_candidate_filter_and_cap(self):
        memory,offer=self.fixture()
        excluded=offer['rootActions'][1]['move'];offer['rootActions'][1]['utility']=-.151
        row=candidate_rows(offer,memory)
        self.assertEqual(len(row['moves']),4)
        self.assertNotIn(excluded,row['moves'])

    def test_fallback_cannot_be_changed(self):
        memory,offer=self.fixture();offer['fallback']=True
        row=candidate_rows(offer,memory)
        self.assertEqual(row['moves'],[offer['baseline']])
        model=Policy();logits,_=model(*batch([row],'cpu'))
        self.assertEqual(float(logits.softmax(-1)[0,0]),1.)

    def test_zero_head_has_declared_exploration(self):
        memory,offer=self.fixture();row=candidate_rows(offer,memory)
        model=Policy();logits,_=model(*batch([row],'cpu'));p=logits.softmax(-1)[0].detach().numpy()
        np.testing.assert_allclose(p,[.8,.2/3,.2/3,.2/3],atol=1e-7)

    def test_malformed_root_inputs_fail_closed(self):
        memory,offer=self.fixture();offer['rootActions'][0]['utility']=float('nan')
        with self.assertRaises(ValueError):candidate_rows(offer,memory)
        memory,offer=self.fixture();offer['rootActions'][0]['move']='a7a6'
        with self.assertRaises(ValueError):candidate_rows(offer,memory)

    def test_both_colors_and_private_features(self):
        for side in (True,False):
            memory,offer=self.fixture(side);row=candidate_rows(offer,memory)
            self.assertEqual(row['features'].shape,(4,24))
            self.assertTrue(np.isfinite(row['features']).all())
            # No referee board argument can enter the feature builder.
            second=candidate_rows(copy.deepcopy(offer),copy.deepcopy(memory))
            np.testing.assert_array_equal(row['features'],second['features'])

    def test_gradient_and_padding(self):
        memory,offer=self.fixture();a=candidate_rows(offer,memory)
        offer['fallback']=True;b=candidate_rows(offer,memory)
        model=Policy();logits,value=model(*batch([a,b],'cpu'))
        self.assertTrue(torch.isfinite(logits).all())
        self.assertTrue(torch.isfinite(value).all())
        loss=-logits.log_softmax(-1)[0,1]+value.square().mean();loss.backward()
        self.assertGreater(float(model.actor.weight.grad.abs().sum()),0.)
        self.assertEqual(float(logits.softmax(-1)[1,1:].sum()),0.)


if __name__=='__main__':unittest.main()
