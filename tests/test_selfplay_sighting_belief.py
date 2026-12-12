import unittest
import numpy as np
import torch
from research.selfplay.private import CHANNELS
from research.selfplay.sighting_belief import SightingBelief,sighting_planes,private_batch
from research.selfplay.belief_model import hidden_loss


class SightingContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):torch.set_num_threads(1)

    def test_stale_content_age_and_visible_empty(self):
        x=torch.zeros(4,1,CHANNELS,8,8)
        x[0,0,10,2,3]=1;x[0,0,12,2,3]=1  # observed enemy queen
        x[3,0,12,2,3]=1  # newly observed empty
        p=sighting_planes(x)
        self.assertEqual(p[0,0,:8,2,3].argmax().item(),5)
        self.assertEqual(p[2,0,:8,2,3].argmax().item(),5)
        self.assertEqual(p[2,0,8,2,3].item(),2/64)
        self.assertEqual(p[3,0,:8,2,3].argmax().item(),0)
        self.assertEqual(p[3,0,8,2,3].item(),0)

    def test_never_observed_not_known_empty(self):
        x=torch.zeros(2,1,CHANNELS,8,8);p=sighting_planes(x)
        self.assertTrue((p[:,:,7]==1).all());self.assertTrue((p[:,:,8]==1).all())

    def test_own_piece_records_no_enemy(self):
        x=torch.zeros(1,1,CHANNELS,8,8);x[0,0,0,1,1]=1;x[0,0,12,1,1]=1
        p=sighting_planes(x);self.assertEqual(p[0,0,0,1,1].item(),1)

    def test_age_clips_and_new_observation_resets(self):
        x=torch.zeros(80,1,CHANNELS,8,8);x[0,0,12,0,0]=1;x[-1,0,12,0,0]=1
        p=sighting_planes(x);self.assertEqual(p[70,0,8,0,0].item(),1);self.assertEqual(p[-1,0,8,0,0].item(),0)

    def test_cache_causal_and_game_isolated(self):
        x=torch.zeros(3,2,CHANNELS,8,8);x[1,0,8,2,2]=1;x[1,0,12,2,2]=1
        full=sighting_planes(x);short=sighting_planes(x[:2,:1])
        torch.testing.assert_close(full[:2,:1],short);self.assertTrue((full[:,1,7]==1).all())

    def test_control_still_carries_recurrent_history(self):
        torch.manual_seed(7);model=SightingBelief();x=torch.zeros(3,1,CHANNELS,8,8);x[0,0,12]=1
        h,z=model.sequence(x,use_sightings=False);last,_=model.sequence(x[-1:],use_sightings=False)
        self.assertGreater(float((h[-1]-last[-1]).abs().max().detach()),1e-5)
        h2,z2=model.sequence(x[:2],use_sightings=False);torch.testing.assert_close(h[:2],h2)

    def test_false_mode_uses_zero_extra_channels(self):
        torch.manual_seed(8);model=SightingBelief();x=torch.zeros(2,1,CHANNELS,8,8);x[0,0,12]=1
        h,z=model.sequence(x,use_sightings=False);hidden=x.new_zeros((1,64));manual=[]
        for event in x:
            hidden,_=model.observe(torch.cat((event,event.new_zeros((1,9,8,8))),1),hidden)
            manual.append(hidden)
        torch.testing.assert_close(h,torch.stack(manual))

    def test_complete_private_trajectory_and_cache_gradient(self):
        from research.selfplay.model import Policy
        from research.selfplay.league import allocate,collect_opponents
        from benchmarks.selfplay_foundation.belief_targets import annotate
        torch.manual_seed(9);actor=Policy();specs=allocate([910000101,910000102],0,[],np.random.default_rng(3))
        episodes,report=collect_opponents(actor,specs,{},'cpu',2048,60);targets=annotate(episodes,report['games'])
        model=SightingBelief();pred=private_batch(model,episodes)
        loss=hidden_loss(pred,torch.tensor(np.concatenate([t['labels'] for t in targets])),
            torch.tensor(np.concatenate([t['masks'] for t in targets])),[len(e.selected) for e in episodes]);loss.backward()
        self.assertGreater(float(model.encoder[0].weight.grad[:,CHANNELS:].abs().sum()),0)
        self.assertGreater(float(model.memory.weight_hh.grad.abs().sum()),0)
        features=torch.tensor(episodes[0].features.copy())[:,None];p=sighting_planes(features)
        # Independently reconstruct each square's last observation with Python.
        last=np.full((8,8),7);age=np.full((8,8),64)
        for i,event in enumerate(episodes[0].features):
            age=np.minimum(age+1,64)
            for r in range(8):
                for c in range(8):
                    if event[12,r,c]:
                        last[r,c]=int(np.argmax(event[6:12,r,c]))+1 if event[6:12,r,c].sum() else 0
                        age[r,c]=0
            np.testing.assert_array_equal(p[i,0,:8].argmax(0).numpy(),last)
            np.testing.assert_array_equal(p[i,0,8].numpy(),age/64)


if __name__=='__main__':unittest.main()
