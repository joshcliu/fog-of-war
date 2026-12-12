import copy
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
import torch
from referee import FowBoard,observation,fow_moves
from research.selfplay.model import Policy
from research.selfplay.private import PrivateStream,pad_actions
from research.selfplay.certified_policy import CertifiedPolicy
from research.selfplay.private_tactics import certify
from research.selfplay.episodes import state_digest


class CertifiedPolicyTests(unittest.TestCase):
    def setUp(self):torch.set_num_threads(1);torch.manual_seed(81600001);self.base=Policy().eval()

    def event(self):
        # Development replay: a visible knight on d3 attacks the king on e1.
        board=FowBoard();streams={s:PrivateStream(s) for s in (True,False)}
        for uci in ['c2c3','b8c6','g1h3','e7e6','e2e4','d8h4',
                    'd2d4','h4h3','g2h3','c6e5','d4e5','g8e7',
                    'd1e2','e7g6','a2a3','g6e5','e2e3','e5d3']:
            for s in streams:streams[s].observe(observation(board,s))
            streams[board.turn].record_move(uci);board.push_uci(uci)
        e=streams[True].observe(observation(board,True))
        return board,e

    def test_disabled_exact_logits_values_and_state(self):
        board,e=self.event();x=torch.from_numpy(np.stack([e.features]));actions,mask=pad_actions([e]);a=torch.from_numpy(actions);m=torch.from_numpy(mask)
        wrapped=CertifiedPolicy.from_base(self.base)
        h,s=self.base.observe(x,self.base.initial_state(1));hh,ss=wrapped.observe(x,wrapped.initial_state(1))
        self.assertTrue(torch.equal(h,hh));self.assertTrue(torch.equal(s,ss[:,:,:32]))
        original=self.base.decision(h,s,a,m);disabled=wrapped.decision(hh,ss,a,m)
        self.assertTrue(all(torch.equal(x,y) for x,y in zip(original,disabled)))

    def test_enabled_mask_matches_private_certificates(self):
        board,e=self.event();model=CertifiedPolicy.from_base(self.base,True);actions,mask=pad_actions([e])
        h,s=model.observe(torch.from_numpy(np.stack([e.features])),model.initial_state(1))
        logits,value=model.decision(h,s,torch.from_numpy(actions),torch.from_numpy(mask))
        flags=[certify(observation(board,True),True,m,e.moves).certified_loss for m in e.moves]
        self.assertTrue(any(flags));self.assertFalse(all(flags))
        self.assertEqual(torch.isneginf(logits[0]).tolist(),flags)
        self.assertTrue(torch.isfinite(logits.softmax(-1)).all())
        self.assertTrue(torch.isfinite(value).all())

    def test_retained_relative_probabilities_and_value(self):
        _,e=self.event();off=CertifiedPolicy.from_base(self.base);on=CertifiedPolicy.from_base(self.base,True)
        x=torch.from_numpy(np.stack([e.features]));a,m=map(torch.from_numpy,pad_actions([e]))
        h,s=off.observe(x,off.initial_state(1));l0,v0=off.decision(h,s,a,m);l1,v1=on.decision(h,s,a,m)
        keep=torch.isfinite(l1);self.assertTrue(torch.equal(l0[keep],l1[keep]));self.assertTrue(torch.equal(v0,v1))

    def test_mode_is_part_of_identity(self):
        off=CertifiedPolicy.from_base(self.base);on=CertifiedPolicy.from_base(self.base,True)
        self.assertNotEqual(state_digest(off),state_digest(on))
        self.assertEqual({k for k in self.base.state_dict()},set(off.state_dict())-{'certificate_enabled'})

    def test_black_canonical_geometry_and_batch_isolation(self):
        board,white_event=self.event();black_board=board.mirror()
        stream=PrivateStream(False)
        # Standalone synthetic view fixture; the first event is passive for Black.
        stream.observe(observation(black_board,False))
        black_event=stream.observe(observation(black_board,False))
        events=[white_event,black_event];model=CertifiedPolicy.from_base(self.base,True)
        a,m=map(torch.from_numpy,pad_actions(events))
        h,s=model.observe(torch.from_numpy(np.stack([e.features for e in events])),model.initial_state(2))
        allowed=model.allowed_mask(s,a,m)
        for i,(b,e,side) in enumerate(zip([board,black_board],events,[True,False])):
            flags=[certify(observation(b,side),side,u,e.moves).certified_loss for u in e.moves]
            self.assertEqual(allowed[i,:len(flags)].tolist(),[not f for f in flags])
        reversed_mask=model.allowed_mask(s.flip(0),a.flip(0),m.flip(0))
        self.assertTrue(torch.equal(allowed.flip(0),reversed_mask))

    def test_all_danger_retains_distribution(self):
        # Build only the known planes: every supplied rook move ignores a knight attack.
        view=['?']*64
        for square,char in [('e1','K'),('d3','n'),('h1','R'),('h2','-'),('h3','-')]:view[chess.parse_square(square)]=char
        from research.selfplay.private import SYMBOLS
        spatial=torch.zeros(1,64,45)
        for square,char in enumerate(view):
            spatial[0,square,44]=char!='?'
            if char in SYMBOLS:spatial[0,square,32+SYMBOLS.index(char)]=1
        actions=torch.tensor([[[7,15,0],[7,23,0]]]);mask=torch.ones(1,2,dtype=torch.bool)
        self.assertTrue(torch.equal(CertifiedPolicy.allowed_mask(spatial,actions,mask),mask))


if __name__=='__main__':unittest.main()
