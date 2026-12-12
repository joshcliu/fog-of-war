import unittest
import numpy as np
import torch
from research.selfplay.belief_model import HiddenSquares, hidden_loss, private_batch
from research.selfplay.environment import Environment
from research.selfplay.private import CHANNELS
from benchmarks.selfplay_foundation.belief_targets import square_targets, annotate


class BeliefContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls): torch.set_num_threads(1)

    def test_causal_prefix(self):
        torch.manual_seed(2); model=HiddenSquares(); x=torch.randn(5,2,CHANNELS,8,8)
        h,z=model.sequence(x); other=x.clone(); other[3:]=100
        h2,z2=model.sequence(other)
        torch.testing.assert_close(h[:3],h2[:3]);torch.testing.assert_close(z[:3],z2[:3])

    def test_reset_ignores_earlier_events(self):
        torch.manual_seed(3);model=HiddenSquares();x=torch.randn(5,1,CHANNELS,8,8)
        h,z=model.sequence(x,reset=True); one,local=model.sequence(x[-1:],reset=True)
        torch.testing.assert_close(model.decode(h[-1],z[-1]),model.decode(one[-1],local[-1]))
        full,_=model.sequence(x);self.assertGreater(float((full[-1]-one[-1]).abs().max().detach()),1e-5)

    def test_separate_batch_and_padding(self):
        torch.manual_seed(4);model=HiddenSquares();x=torch.randn(4,2,CHANNELS,8,8)
        h,z=model.sequence(x);single,local=model.sequence(x[:2,:1])
        torch.testing.assert_close(h[:2,:1],single);torch.testing.assert_close(z[:2,:1],local)

    def test_hidden_mask_and_equal_game_weight(self):
        logits=torch.zeros(3,64,7,requires_grad=True);labels=torch.zeros(3,64,dtype=torch.long)
        mask=torch.zeros(3,64,dtype=torch.bool);mask[:,0]=True;labels[:,1:]=-1000
        loss=hidden_loss(logits,labels,mask,[1,2]);self.assertAlmostEqual(float(loss.detach()),np.log(7),places=6)
        loss.backward();self.assertEqual(float(logits.grad[:,1:].abs().sum()),0)
        self.assertAlmostEqual(float(logits.grad[0,0,0]),2*float(logits.grad[1,0,0]),places=6)

    def test_invalid_alignment(self):
        with self.assertRaises(ValueError):
            hidden_loss(torch.zeros(2,64,7),torch.zeros(2,64,dtype=torch.long),torch.ones(2,64,dtype=torch.bool),[1])
        with self.assertRaises(ValueError):
            hidden_loss(torch.zeros(1,64,7),torch.zeros(1,64,dtype=torch.long),torch.zeros(1,64,dtype=torch.bool),[1])

    def test_fully_visible_decision_is_not_a_target(self):
        logits=torch.zeros(2,64,7,requires_grad=True);labels=torch.zeros(2,64,dtype=torch.long)
        mask=torch.zeros(2,64,dtype=torch.bool);mask[0,0]=True
        loss=hidden_loss(logits,labels,mask,[2]);loss.backward()
        self.assertAlmostEqual(float(loss.detach()),np.log(7),places=6)
        self.assertEqual(float(logits.grad[1].abs().sum()),0)

    def test_metrics_use_hidden_targets_and_game_average(self):
        from benchmarks.selfplay_foundation.belief_probe import game_metrics
        probabilities=np.full((2,64,7),1/7);target=dict(labels=np.zeros((2,64),np.int64),
            masks=np.zeros((2,64),bool),recent=np.zeros((2,64),bool))
        target['masks'][0,:3]=True
        metrics=game_metrics(probabilities,target)
        self.assertAlmostEqual(metrics['hiddenNll'],np.log(7));self.assertAlmostEqual(metrics['hiddenBrier'],6/7)
        self.assertIsNone(metrics['recentNll']);self.assertEqual(metrics['hiddenSquares'],3)

    def test_targets_canonical_both_colors(self):
        env=Environment()
        for side in (True,False):
            target,mask=square_targets(env._board,side,env.events[side].features)
            self.assertEqual(target[60],6);self.assertEqual(target[56],4);self.assertEqual(target[48],1)
            self.assertTrue(mask[60]);self.assertEqual(target[4],0)

    def test_current_visible_target_is_ignored(self):
        torch.manual_seed(5);model=HiddenSquares();env=Environment()
        x=torch.tensor(env.events[True].features.copy())[None,None];h,z=model.sequence(x)
        before=model.decode(h[-1],z[-1]).detach().clone()
        targets,masks=square_targets(env._board,True,env.events[True].features)
        targets[:]=6
        torch.testing.assert_close(before,model.decode(h[-1],z[-1]))

    def test_authentic_complete_game_alignment_and_gradient(self):
        from research.selfplay.model import Policy
        from research.selfplay.league import allocate,collect_opponents
        torch.manual_seed(6);policy=Policy();spec=allocate([910000001,910000002],0,[],np.random.default_rng(2))
        episodes,report=collect_opponents(policy,spec,{},'cpu',2048,60)
        labels=annotate(episodes,report['games']);model=HiddenSquares()
        pred=private_batch(model,episodes);loss=hidden_loss(pred,
            torch.tensor(np.concatenate([r['labels'] for r in labels])),
            torch.tensor(np.concatenate([r['masks'] for r in labels])),[len(e.selected) for e in episodes])
        loss.backward();self.assertGreater(float(model.memory.weight_hh.grad.abs().sum()),0)
        copied=episodes[0].features.copy();copied[0,0,0,0]+=1
        old=episodes[0].features;episodes[0].features=copied
        try:
            with self.assertRaises(ValueError):annotate(episodes,report['games'])
        finally:episodes[0].features=old


if __name__=='__main__':unittest.main()
