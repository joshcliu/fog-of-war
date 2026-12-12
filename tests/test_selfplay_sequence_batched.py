"""Prepared contracts for a separate, unexecuted training-throughput study."""
import copy
import unittest

import numpy as np
import torch

from research.selfplay.environment import Environment
from research.selfplay.model import Policy
from research.selfplay.sequence_batched import sequence_batched


def private_fixture():
    env=Environment();events=[np.stack([env.events[s].features for s in (True,False)])]
    for move in ['e2e4','e7e5','g1f3','b8c6','f1b5','a7a6','b5a4','g8f6',
                 'e1g1','f8e7','f1e1','b7b5']:
        env.step(move)
        events.append(np.stack([env.events[s].features for s in (True,False)]))
    return torch.from_numpy(np.stack(events))


class SequenceContracts(unittest.TestCase):
    def check_device(self,device):
        torch.set_num_threads(1);torch.manual_seed(75610001)
        torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False
        base=Policy().to(device);fast=copy.deepcopy(base)
        x=private_fixture().to(device);initial=base.initial_state(2,device)
        initial[:,0]=.25
        a,sa=base.sequence(x,initial);b,sb=sequence_batched(fast,x,initial)
        torch.testing.assert_close(a,b,atol=3e-6,rtol=1e-5)
        torch.testing.assert_close(sa,sb,atol=3e-6,rtol=1e-5)
        (a.square().mean()+sa.square().mean()).backward()
        (b.square().mean()+sb.square().mean()).backward()
        for (name,p),(other,q) in zip(base.named_parameters(),fast.named_parameters()):
            self.assertEqual(name,other)
            if p.grad is None:self.assertIsNone(q.grad)
            else:torch.testing.assert_close(p.grad,q.grad,atol=1e-6,rtol=1e-4,msg=name)
        # Padding and another player's later events cannot alter a valid prefix.
        padded=torch.cat((x,torch.zeros_like(x[:3])))
        with torch.no_grad():
            whole,_=sequence_batched(fast,padded,initial)
            alone,_=sequence_batched(fast,x[:5,:1],initial[:1])
        torch.testing.assert_close(whole[:5,0],alone[:,0],atol=3e-6,rtol=1e-5)

    def test_cpu_private_outputs_and_gradients(self):self.check_device('cpu')

    @unittest.skipUnless(torch.cuda.is_available(),'GPU study must separately require CUDA')
    def test_cuda_private_outputs_and_gradients(self):self.check_device('cuda')

    def test_empty_or_malformed_sequence_rejected(self):
        model=Policy()
        for shape in [(0,2,23,8,8),(2,0,23,8,8),(2,23,8,8)]:
            with self.assertRaises(ValueError):sequence_batched(model,torch.zeros(shape))


if __name__=='__main__':unittest.main()
