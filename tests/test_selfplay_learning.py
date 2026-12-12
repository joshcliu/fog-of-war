"""Training-data/replay tests; run remotely under a separately frozen protocol."""
import copy
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
import torch

from research.selfplay.environment import Environment
from research.selfplay.episodes import PlayerEpisode, BatchAborted, collect_complete, state_digest, save_private_batch
from research.selfplay.learner import audit_behavior, replay, update
from research.selfplay.model import Policy
from research.selfplay.private import PrivateStream, pad_actions
from research.selfplay.bot import load
from research.selfplay.evaluation import evaluate_rules, rule_choice
from research.selfplay.private import PrivateEvent, CHANNELS
from referee import Bot, FowBoard, observation, outcome, position_key, fow_moves


def scripted(model):
    """Synthetic protocol fixture, never a self-play-strength/training result."""
    env=Environment(); histories={True:[],False:[]}; records={True:[],False:[]}
    hidden=model.initial_state(2)
    with torch.no_grad():
        for move in ['f2f3','e7e5','g2g4','d8h4','a2a3']:
            events=[env.events[s] for s in (True,False)]
            for s,e in zip((True,False),events): histories[s].append(e.features)
            hidden,spatial=model.observe(torch.from_numpy(np.stack([e.features for e in events])),hidden)
            side=env.side_to_move; i=0 if side else 1; event=events[i]
            actions,mask=pad_actions([event])
            logits,value=model.decision(hidden[i:i+1],spatial[i:i+1],torch.from_numpy(actions),torch.from_numpy(mask))
            selected=event.moves.index(move)
            records[side].append((len(env.moves),event.actions,selected,float(logits.log_softmax(-1)[0,selected]),float(value[0])))
            _,rewards=env.step(move)
    episodes=[]
    for side in (True,False):
        rows=records[side]
        episodes.append(PlayerEpisode(74710001,side,np.stack(histories[side]),
            np.array([r[0] for r in rows]),tuple(r[1] for r in rows),np.array([r[2] for r in rows]),
            np.array([r[3] for r in rows],dtype=np.float32),np.array([r[4] for r in rows],dtype=np.float32),rewards[side]))
    return episodes


class TrainingContracts(unittest.TestCase):
    def setUp(self):
        torch.set_num_threads(1); torch.manual_seed(74710101)
        self.model=Policy().eval(); self.data=scripted(self.model)

    def test_private_replay_matches_behavior(self):
        report=audit_behavior(self.model,self.data,state_digest(self.model),'cpu',tolerance=1e-5)
        self.assertEqual(report['decisions'],5)
        self.assertEqual([e.reward for e in self.data],[-1.,1.])
        self.assertEqual([len(e.features) for e in self.data],[5,5])
        self.assertEqual([len(e.selected) for e in self.data],[3,2])

    def test_stale_weights_or_corrupt_probabilities_rejected(self):
        digest=state_digest(self.model)
        corrupt=copy.deepcopy(self.data); corrupt[0].logprob[0]+=.1
        with self.assertRaises(ValueError): audit_behavior(self.model,corrupt,digest,'cpu')
        with torch.no_grad(): next(self.model.parameters()).add_(.01)
        with self.assertRaises(ValueError): audit_behavior(self.model,self.data,digest,'cpu')

    def test_missing_passive_observation_or_wrong_perspective_rejected(self):
        corrupt=copy.deepcopy(self.data[0]); corrupt.features=corrupt.features[:-1]
        with self.assertRaises(ValueError): corrupt.validate()
        corrupt=copy.deepcopy(self.data[1]); corrupt.side=True
        with self.assertRaises(ValueError): corrupt.validate()

    def test_padding_does_not_change_valid_policy(self):
        short=copy.deepcopy(self.data[1]); long=self.data[0]
        # Synthetic shorter complete-stream fixture, for padding only.
        short.features=short.features[:3]; short.decision_steps=short.decision_steps[:1]
        short.actions=short.actions[:1]; short.selected=short.selected[:1]
        short.logprob=short.logprob[:1]; short.values=short.values[:1]
        with torch.no_grad():
            logits,values,selected=replay(self.model,[short,long],'cpu')
            single,sv,ss=replay(self.model,[short],'cpu')
            a=logits.log_softmax(-1).gather(1,selected[:,None]).flatten()[:len(short.selected)]
            b=single.log_softmax(-1).gather(1,ss[:,None]).flatten()
            torch.testing.assert_close(a,b,atol=1e-5,rtol=1e-5)
            torch.testing.assert_close(values[:len(short.selected)],sv,atol=1e-5,rtol=1e-5)

    def test_actual_complete_batch_preserves_all_seeds_and_weights(self):
        digest=state_digest(self.model)
        data,report=collect_complete(self.model,[74710201,74710202],'cpu',2048,120.)
        self.assertEqual(len(data),4)
        self.assertEqual([g['seed'] for g in report['games']],[74710201,74710202])
        self.assertTrue(report['allInitialGamesFinished'])
        self.assertEqual(state_digest(self.model),digest)
        self.assertEqual(sum(e.reward for e in data),0.)
        audit_behavior(self.model,data,digest,'cpu')

    def test_cutoff_aborts_instead_of_manufacturing_draw(self):
        with self.assertRaises(BatchAborted) as caught:
            collect_complete(self.model,[74710301],'cpu',1,30.)
        audit=caught.exception.audit
        self.assertFalse(audit['trainable'])
        self.assertEqual(len(audit['unfinished']),1)
        self.assertIsNone(audit['unfinished'][0]['terminal'])

    def test_full_history_gradients_and_update_finite(self):
        before=state_digest(self.model)
        result=update(self.model,torch.optim.Adam(self.model.parameters(),lr=1e-4),self.data,
                      before,np.random.default_rng(74710401),'cpu',epochs=2,batch_players=2)
        self.assertGreater(result['optimizerSteps'],0)
        self.assertNotEqual(result['afterDigest'],before)
        self.assertTrue(all(np.isfinite(r['loss']) for r in result['minibatches']))
        # A passive observation must affect the subsequent actor via memory.
        features=torch.from_numpy(self.data[0].features.copy()).unsqueeze(1).requires_grad_(True)
        states,spatial=self.model.sequence(features)
        self.model.value(states[-1]).sum().backward()
        self.assertGreater(float(features.grad[1].abs().sum()),0.)

    def test_private_archive_and_deployment_weights_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'private.npz'; save_private_batch(path,self.data)
            with np.load(path,allow_pickle=False) as f:
                self.assertTrue(all(not f[k].dtype.hasobject for k in f.files))
                self.assertFalse(any('fen' in k or 'board' in k for k in f.files))
                np.testing.assert_array_equal(f['p0_features'],self.data[0].features)
            checkpoint=Path(tmp)/'model.pt'
            torch.save({'state':self.model.state_dict(),'memorySize':128,'trainingUpdates':0},checkpoint)
            self.assertEqual(state_digest(load(checkpoint)),state_digest(self.model))

    def test_wire_matches_private_replay_with_queued_observations(self):
        import chess
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint=Path(tmp)/'model.pt'
            torch.save({'state':self.model.state_dict(),'memorySize':128,'trainingUpdates':0},checkpoint)
            for side in (True,False):
                trajectories=[]
                for queued in (False,True):
                    board=FowBoard(); reps=Counter({position_key(board):1})
                    stream=PrivateStream(side); hidden=self.model.initial_state(1)
                    rng=np.random.default_rng(74710501); opponent=np.random.default_rng(74710502)
                    bot=Bot([sys.executable,'-m','research.selfplay.bot','--model',str(checkpoint),
                             '--seed','74710501'],side,180.,2.)
                    pending=[]; played=[]
                    try:
                        with torch.no_grad():
                            for ply in range(48):
                                if outcome(board,reps): break
                                view=observation(board,side)
                                event=stream.observe(view)
                                hidden,spatial=self.model.observe(torch.from_numpy(np.stack([event.features])),hidden)
                                if queued: pending.append((view,ply))
                                else: bot.observe(view,ply)
                                if board.turn==side:
                                    for value,origin_ply in pending: bot.observe(value,origin_ply)
                                    pending=[]
                                    actions,mask=pad_actions([event])
                                    logits,_=self.model.decision(hidden,spatial,torch.from_numpy(actions),torch.from_numpy(mask))
                                    probabilities=logits.softmax(-1)[0].numpy().astype(np.float64)
                                    probabilities/=probabilities.sum()
                                    expected=event.moves[int(rng.choice(len(event.moves),p=probabilities))]
                                    actual,_=bot.move(180.)
                                    self.assertEqual(actual,expected)
                                    stream.record_move(actual)
                                else:
                                    legal=sorted(m.uci() for m in fow_moves(board))
                                    actual=legal[int(opponent.integers(len(legal)))]
                                played.append(actual); board.push(chess.Move.from_uci(actual))
                                reps[position_key(board)]+=1
                        self.assertIsNone(bot.failure)
                    finally: bot.close()
                    self.assertIsNone(bot.failure)
                    trajectories.append(played)
                self.assertEqual(trajectories[0],trajectories[1])

    def test_capture_opponent_uses_private_visible_material(self):
        # Three legal candidates: quiet move, visible queen capture, and pawn
        # capture. This opponent has no board or transcript parameter to inspect.
        planes=np.zeros((CHANNELS,64),dtype=np.float32)
        planes[0,8]=1;planes[10,17]=1;planes[6,19]=1
        event=PrivateEvent(planes.reshape(CHANNELS,8,8),True,
            ('a2a3','a2b3','c2d3'),np.asarray([[8,16,0],[8,17,0],[10,19,0]]))
        rng=np.random.default_rng(74710601)
        self.assertEqual(rule_choice(event,rng,'capture'),1)
        with self.assertRaises(ValueError):rule_choice(event,rng,'unknown')

    def test_heldout_evaluation_finishes_both_colors_without_learning(self):
        digest=state_digest(self.model)
        report=evaluate_rules(self.model,[74710602],'uniform','cpu',2048,120.)
        self.assertEqual(report['gameCount'],2)
        self.assertEqual([g['candidateWhite'] for g in report['games']],[True,False])
        self.assertTrue(all(g['terminal'] is not None for g in report['games']))
        self.assertEqual(report['points'],2*sum(report['pairedPoints']))
        self.assertFalse(report['clocked']);self.assertFalse(report['strengthEvidence'])
        self.assertEqual(digest,state_digest(self.model))

    def test_heldout_cutoff_remains_unfinished(self):
        with self.assertRaises(BatchAborted) as caught:
            evaluate_rules(self.model,[74710603],'capture','cpu',1,30.)
        self.assertEqual(len(caught.exception.audit['unfinished']),2)
        self.assertFalse(caught.exception.audit['strengthEvidence'])
        self.assertTrue(all(g['terminal'] is None for g in caught.exception.audit['unfinished']))


if __name__=='__main__': unittest.main()
