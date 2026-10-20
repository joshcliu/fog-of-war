"""Analytical game checks, information structure and engine integration."""
import itertools
import random
from pathlib import Path
import subprocess
import sys
import unittest

import chess
from referee import FowBoard, observation, fow_moves
from reference.belief import ExactBelief, BeliefLimit, key
from reference.search import Info, Node, Root, Group, PRM, Recall, Search, cfr_pass, value, purify
from reference.evaluator import Stockfish, bounded, terminal


def kuhn():
    infos = {}
    def build(cards, history):
        winner = 1 if cards[0] > cards[1] else -1
        payoff = {'cc': winner, 'bc': 2 * winner, 'cbc': 2 * winner,
                  'bf': 1, 'cbf': -1}.get(history)
        if payoff is not None:
            return Node(None, (), float(payoff), True)
        player = len(history) % 2 == 0
        actions = ['f', 'c'] if history.endswith('b') else ['c', 'b']
        identity = (player, cards[0 if player else 1], history)
        info = infos.setdefault(identity, Info(identity, player, actions))
        return Node(None, (), info=info, children=[build(cards, history + a) for a in actions])
    roots = [(build(cards, ''), 1/6) for cards in itertools.permutations(range(3), 2)]
    return roots, infos


def best_response(roots, infos, player):
    """Independent exhaustive enumeration of pure strategies (64 in Kuhn)."""
    selected = [i for i in infos.values() if i.player == player]
    strategies = [i.rm.strategy[:] for i in selected]
    scores = []
    for choices in itertools.product(*(range(len(i.actions)) for i in selected)):
        for info, a in zip(selected, choices):
            info.rm.strategy = [float(k == a) for k in range(len(info.actions))]
        scores.append(sum(p * value(n) for n, p in roots))
    for info, strategy in zip(selected, strategies):
        info.rm.strategy = strategy
    return max(scores) if player else min(scores)


class SolverTests(unittest.TestCase):
    def test_kuhn_last_iterate_value_and_exploitability(self):
        roots, infos = kuhn()
        for _ in range(6000):
            cfr_pass(roots, True, True)
            cfr_pass(roots, False, True)
        score = sum(p * value(n) for n, p in roots)
        gap = best_response(roots, infos, True) - best_response(roots, infos, False)
        self.assertAlmostEqual(score, -1/18, delta=.005)
        self.assertLess(gap, .015)

    def test_shared_information_prevents_seeing_hidden_action(self):
        # Sequential representation of matching pennies. Black cannot see white's action.
        white, black = Info(('white',), True, [0,1]), Info(('black',), False, [0,1])
        root = Node(None, (), info=white, children=[Node(None, (), info=black,
            children=[Node(None, (), float(1 if a==b else -1), True) for b in range(2)]) for a in range(2)])
        white.rm = PRM(2, 0)
        black.rm = PRM(2, 0)
        for _ in range(2000):
            cfr_pass([(root,1.)],True,True)
            cfr_pass([(root,1.)],False,True)
        for info in (white,black):
            self.assertAlmostEqual(info.rm.strategy[0], .5, delta=.01)
        self.assertAlmostEqual(value(root), 0., delta=.01)

    def test_gadget_maxmargin_and_resolve_objectives(self):
        # One shared decision in two possible worlds: A=(1,-1), B=(-1,1).
        # With zero alternate values, the unique safe mixture is (1/2,1/2).
        info = Info(('actual',),True,['A','B'])
        info.rm = PRM(2,0)
        roots = [Root(Node(None,(),info=info,children=[Node(None,(),x,True) for x in row]))
                 for row in ((1.,-1.),(-1.,1.))]
        search=Search(True,Recall(),[],random.Random(1))
        search.groups=[Group([r],[1.],0.,.5) for r in roots]
        search.selector=Info(('selector',),False,[0,1])
        search.update_reaches()
        for _ in range(4000):
            search.iteration()
        self.assertAlmostEqual(info.rm.strategy[0],.5,delta=.015)
        # Unsafe game: both worlds prefer A, but the impossible alternate is 2.
        for group in search.groups:
            group.alt=2.
            group.roots[0].node.children[0].value=1.
            group.roots[0].node.children[1].value=-1.
        for _ in range(200):
            search.iteration()
        self.assertEqual(search.pmax,1.)
        self.assertEqual(info.rm.strategy,[1.,0.])

    def test_unfrozen_order_two_carry_keeps_opponent_indistinguishable_histories(self):
        search=Search(True,Recall(),[],random.Random(0))
        actual=Node(FowBoard(),(7,11))
        bluff=Node(FowBoard(),(7,12))
        unrelated=Node(FowBoard(),(8,13))
        search.groups=[Group([Root(n)],[1.],0.,reach=1/3) for n in (actual,bluff,unrelated)]
        carried=search.harvest(0,11)
        self.assertEqual([r.node for r in carried],[actual,bluff])
        self.assertEqual(carried[1].node.histories[True],12)

    def test_recall_preserves_history_beyond_current_view(self):
        recall=Recall()
        a=recall.append(recall.append(0,'old-A'),'same-now')
        b=recall.append(recall.append(0,'old-B'),'same-now')
        self.assertNotEqual(a,b)
        self.assertEqual(a,recall.append(recall.append(0,'old-A'),'same-now'))

    def test_expansion_records_observations_for_both_players_after_own_move(self):
        class Evaluator:
            def children(self, board, moves, children):
                return [0.] * len(children)
        recall=Recall(); board=FowBoard()
        histories=tuple(recall.append(0,'o:'+observation(board,side)) for side in (False,True))
        search=Search(True,recall,[Evaluator()],random.Random(0))
        root=search.leaf(board,histories)
        search.expand(root,search.evaluators[0])
        for move,child in zip(root.info.actions,root.children):
            ours=recall.append(histories[True],'a:'+move.uci())
            ours=recall.append(ours,'o:'+observation(child.board,True))
            theirs=recall.append(histories[False],'o:'+observation(child.board,False))
            self.assertEqual(child.histories,(theirs,ours))

    def test_gift_credits_opponent_mistake_and_refreshes_stale_values(self):
        # Black chooses between a sure win and a sure loss, each with probability 1/2.
        # Its mistake grants us a gift of 1, so a raw value of +1 becomes alt=0.
        board=FowBoard();board.push_uci('e2e4')
        leaves=[]
        for uci,payoff in [('e7e5',-1.),('d7d5',1.)]:
            after=board.copy();after.push_uci(uci)
            leaves.append(Node(after,(7,11),payoff))
        info=Info(('black',),False,['a','b'])
        info.cf_values=[999.,999.]  # Must not use these stale cached values.
        root=Node(board,(6,10),info=info,children=leaves)
        search=Search(True,Recall(),[],random.Random(0))
        search.groups=[Group([Root(root,gift=99.)],[1.],0.,reach=1.)]
        carried=search.harvest(2,11)
        self.assertEqual([r.gift for r in carried],[0.,1.])
        self.assertEqual([r.alternate for r in carried],[-1.,0.])
        self.assertEqual(info.rm.updates,0)

    def test_gadget_root_gift_preserves_existing_alternate(self):
        # Choosing the better-than-average root is itself an opponent gift.
        search=Search(True,Recall(),[],random.Random(0))
        a=Root(Node(FowBoard(),(1,11),.8))
        b=Root(Node(FowBoard(),(2,12),-.2))
        search.groups=[Group([a],[1.],.3,reach=.5),Group([b],[1.],.3,reach=.5)]
        carried=search.harvest(0,11)
        self.assertAlmostEqual(carried[0].gift,.5)
        self.assertAlmostEqual(carried[0].alternate,.3)

    def test_expansion_variance_samples_every_action_on_every_visit(self):
        info=Info(('a',),True,[0,1])
        info.utilities=[.7,-.2]
        info.visit(0)
        self.assertEqual(info.selected,[1,0])
        self.assertEqual(info.count,[3,3])
        self.assertAlmostEqual(info.mean[0],.7/3)
        self.assertAlmostEqual(info.mean[1],-.2/3)

    def test_purification_reassigns_unstable_and_fourth_action_mass(self):
        _,p=purify([.4,.3,.2,.1],[True,False,True,True],True,random.Random(1))
        self.assertEqual(p,[.7,0.,.2,.1])
        _,p=purify([.4,.3,.2,.1],[True]*4,True,random.Random(1))
        self.assertAlmostEqual(p[0],.5)
        self.assertEqual(p[3],0.)
        self.assertEqual(purify([.4,.6],[True]*2,False,random.Random(1))[1],[0.,1.])


class EnumerationTests(unittest.TestCase):
    def test_full_truth_retained_under_both_players_observation_histories(self):
        board=FowBoard()
        beliefs={side:ExactBelief(side) for side in (True,False)}
        moves=['e2e4','e7e5','g1f3','b8c6','f1b5','a7a6']
        for uci in moves:
            for side,belief in beliefs.items():
                belief.observe(observation(board,side))
                self.assertIn(key(board),belief.positions)
                self.assertTrue(all(observation(b,side)==observation(board,side) for b in belief.positions.values()))
            move=chess.Move.from_uci(uci)
            beliefs[board.turn].record_move(move)
            board.push(move)
        for side,belief in beliefs.items():
            belief.observe(observation(board,side))
            self.assertIn(key(board),belief.positions)

    def test_capacity_fails_explicitly_without_particle_substitution(self):
        board=FowBoard();belief=ExactBelief(False,capacity=1)
        belief.observe(observation(board,False))
        board.push_uci('e2e4')
        with self.assertRaises(BeliefLimit):
            belief.observe(observation(board,False))

    def test_terminal_detects_exposed_king_but_allows_responding_to_attack(self):
        board=FowBoard('k3r3/8/8/8/8/8/8/4K3 w - - 0 1')
        self.assertIsNone(terminal(board))
        board.push_uci('e1e2')
        self.assertEqual(terminal(board),-1.)


@unittest.skipUnless((Path(__file__).resolve().parents[1]/'reference/assets/stockfish14').exists(),'run setup_stockfish.py')
class EngineTests(unittest.TestCase):
    def test_native_protocol_both_colors(self):
        root=Path(__file__).resolve().parents[1]
        for side in (True,False):
            board=FowBoard()
            inputs=['fow',('w' if side else 'b')+' 180 2',observation(board,side)]
            if not side:
                board.push_uci('e2e4')
                inputs.append(observation(board,side))
            inputs.append('180')
            result=subprocess.run([sys.executable,'-u',str(root/'reference/bot.py'),
                                   '--rounds','10','--serial','--worlds','256'],
                                  input='\n'.join(inputs)+'\n',capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            lines=result.stdout.splitlines()
            self.assertEqual(len(lines),2,result.stdout)
            self.assertEqual(lines[0],'ready')
            self.assertTrue(lines[1].startswith('move '))
            self.assertIn(chess.Move.from_uci(lines[1][5:]),fow_moves(board))

    def test_native_multi_pv_and_fow_castling_out_of_check(self):
        evaluator=Stockfish()
        try:
            board=FowBoard('k3r3/8/8/8/8/8/8/4K2R w K - 0 1')
            moves=fow_moves(board)
            children=[]
            for move in moves:
                child=board.copy();child.push(move);children.append(child)
            values=evaluator.children(board,moves,children)
            self.assertEqual(len(values),len(moves))
            self.assertTrue(all(-1<=v<=1 for v in values))
            self.assertEqual(evaluator.castle_fallbacks,1)
            self.assertEqual(values[moves.index(chess.Move.from_uci('e1e2'))],-1.)
        finally:
            evaluator.close()


if __name__=='__main__':
    unittest.main()
