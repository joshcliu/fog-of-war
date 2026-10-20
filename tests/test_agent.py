import random
import unittest
import chess
from referee import FowBoard, fow_moves, observation
from belief import Belief, Evidence, Particle
from policy import Agent


class BeliefTests(unittest.TestCase):
    def test_black_sees_initial_state_then_white_move(self):
        b=FowBoard(); belief=Belief(False,seed=3,capacity=100)
        belief.observe(observation(b,False))
        self.assertEqual(len(belief.particles),1)
        b.push_uci('e2e4'); belief.observe(observation(b,False))
        self.assertTrue(belief.particles)
        self.assertTrue(all(p.board.turn==False for p in belief.particles))
        self.assertTrue(any(p.board.board_fen()==b.board_fen() for p in belief.particles))

    def test_own_move_and_two_observations_are_not_two_enemy_moves(self):
        b=FowBoard(); belief=Belief(True,seed=3,capacity=100)
        belief.observe(observation(b,True))
        move=chess.Move.from_uci('e2e4'); belief.record_move(move); b.push(move)
        belief.observe(observation(b,True))
        self.assertEqual(len(belief.particles),1)
        self.assertEqual(belief.particles[0].board.board_fen(),b.board_fen())
        b.push_uci('e7e5'); belief.observe(observation(b,True))
        self.assertTrue(any(p.board.board_fen()==b.board_fen() for p in belief.particles))
        self.assertTrue(all(Evidence(observation(b,True),True).matches(p.board) for p in belief.particles))

    def test_visibility_mask_is_evidence(self):
        b=FowBoard('k7/8/8/8/8/4r3/4P3/7K w - - 0 1')
        evidence=Evidence(observation(b,True),True)
        empty=b.copy(); empty.remove_piece_at(chess.E3)
        self.assertTrue(evidence.matches(b))
        self.assertFalse(evidence.matches(empty))

    def test_resampling_preserves_normalized_weights_and_bound(self):
        belief=Belief(True,seed=5,capacity=5)
        board=FowBoard(); particles=[]
        for move in fow_moves(board):
            b=board.copy(); b.push(move); particles.append(Particle(b,1.))
        sampled=belief._compress(particles)
        self.assertLessEqual(len(sampled),5)
        self.assertAlmostEqual(sum(p.weight for p in sampled),1.)
        self.assertTrue(all(p.board.turn==False for p in sampled))

    def test_depletion_is_reported_not_silently_reconstructed(self):
        belief=Belief(True)
        b=FowBoard('k7/8/8/8/8/8/8/7K w - - 0 1')
        belief.observe(observation(b,True))
        self.assertEqual(belief.particles,[])
        self.assertEqual(belief.depletions,1)

    def test_observation_after_own_move_proves_our_king_survived(self):
        danger=FowBoard('1r6/6k1/8/8/8/8/8/1K6 b - - 0 1')
        safe=FowBoard('7r/6k1/8/8/8/8/8/1K6 b - - 0 1')
        self.assertEqual(observation(danger,True),observation(safe,True))
        belief=Belief(True); belief.started=True; belief.own_pending=True
        belief.particles=[Particle(danger,.5),Particle(safe,.5)]
        belief.observe(observation(safe,True))
        self.assertEqual(len(belief.particles),1)
        self.assertEqual(belief.particles[0].board.board_fen(),safe.board_fen())


class PolicyTests(unittest.TestCase):
    def fixture(self, boards):
        agent=Agent(True,seed=8)
        view=observation(boards[0],True)
        self.assertTrue(all(observation(b,True)==view for b in boards))
        agent.tracker.observe(view)
        agent.belief.particles=[Particle(b,1/len(boards)) for b in boards]
        agent.belief.view=view
        return agent

    def test_hidden_queen_threat_common_action_is_safe_across_hypotheses(self):
        # Derived from arena srwtde94 ply 56; queen location is hidden in both.
        a=FowBoard('5k2/5pbp/1n1p2p1/2pPn3/1p2qN1P/1P2N1P1/3R1PK1/2B5 w - - 0 29')
        b=a.copy(); b.remove_piece_at(chess.E4); b.set_piece_at(chess.A8,chess.Piece(chess.QUEEN,False))
        agent=self.fixture([a,b]); move=agent.choose()
        for board in (a,b):
            after=board.copy(); after.push(move)
            self.assertFalse(after.is_attacked_by(False,after.king(True)),move.uci())
        self.assertEqual(agent.last_metrics['sampledKingRisk'],0)

    def test_visible_threat_outweighs_free_queen(self):
        b=FowBoard('7k/8/8/8/8/q7/R3r3/4K3 w - - 0 1')
        agent=Agent(True,seed=2,mode='visible'); agent.tracker.observe(observation(b,True))
        move=agent.choose(); b.push(move)
        self.assertFalse(b.is_attacked_by(False,b.king(True)),move.uci())

    def test_depleted_fallback_keeps_move_legal(self):
        b=FowBoard('k7/8/8/8/8/4r3/4P3/7K w - - 0 1')
        agent=Agent(True,seed=6); agent.observe(observation(b,True))
        self.assertFalse(agent.belief.particles)
        self.assertIn(agent.choose(),fow_moves(b))

    def test_same_observation_history_same_decision(self):
        a=Agent(True,seed=9); b=Agent(True,seed=9)
        view=observation(FowBoard(),True)
        a.observe(view); b.observe(view)
        self.assertEqual(a.choose(),b.choose())


if __name__=='__main__':
    unittest.main()
