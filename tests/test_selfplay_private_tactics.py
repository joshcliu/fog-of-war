import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from research.selfplay.private_tactics import certify


def partial(pieces, empty=()):
    cells = ['?']*64
    for square in empty: cells[chess.parse_square(square)] = '-'
    for square, symbol in pieces.items(): cells[chess.parse_square(square)] = symbol
    return ''.join(cells)


class PrivateTacticsTests(unittest.TestCase):
    def test_hidden_ray_is_not_assumed_empty(self):
        pieces={'e1':'K','e8':'r','a2':'P'}
        clear=['a3','e2','e3','e4','e5','e6','e7']
        full=partial(pieces,clear)
        self.assertTrue(certify(full,True,'a2a3',('a2a3',)).certified_loss)
        fog=list(full);fog[chess.E4]='?'
        self.assertFalse(certify(''.join(fog),True,'a2a3',('a2a3',)).certified_loss)

    def test_known_blocker_and_departing_piece(self):
        view=partial({'e1':'K','e8':'r','e2':'R'},['e3','e4','e5','e6','e7','d2'])
        self.assertFalse(certify(view,True,'e2e3',('e2e3',)).certified_loss)
        self.assertTrue(certify(view,True,'e2d2',('e2d2',)).certified_loss)

    def test_knights_kings_and_pawn_orientation(self):
        for side,king,pawn,square,move in [(True,'e1','p','d2','a2a3'),(False,'e8','P','d7','a7a6')]:
            start,end=move[:2],move[2:4]
            view=partial({king:'K' if side else 'k',square:pawn,start:'P' if side else 'p'},[end])
            self.assertTrue(certify(view,side,move,(move,)).certified_loss)
        for square,symbol in [('d3','n'),('d2','k')]:
            self.assertTrue(certify(partial({'e1':'K',square:symbol,'a2':'P'},['a3']),True,'a2a3',('a2a3',)).certified_loss)

    def test_capture_removes_attacker(self):
        view=partial({'e1':'K','d3':'n','d1':'R'},['d2'])
        certificate=certify(view,True,'d1d3',('d1d3',))
        self.assertFalse(certificate.certified_loss)
        self.assertEqual(certificate.known_after[chess.D3],'R')

    def test_en_passant_reveals_line_without_truth_input(self):
        view=partial({'h5':'K','g5':'P','f5':'p','a5':'r'},['b5','c5','d5','e5','f6'])
        result=certify(view,True,'g5f6',('g5f6',))
        self.assertEqual(result.attackers,('a5',))
        self.assertEqual(result.known_after[chess.F5],'-')

    def test_castling_moves_both_pieces_and_ignores_transit_check(self):
        # End position, not the orthodox through-check prohibition, is relevant.
        view=partial({'e1':'K','h1':'R','e8':'r'},['f1','g1','e2','e3','e4','e5','e6','e7'])
        result=certify(view,True,'e1g1',('e1g1',))
        self.assertFalse(result.certified_loss)
        self.assertEqual(result.known_after[chess.F1],'R')
        self.assertEqual(result.known_after[chess.H1],'-')
        self.assertEqual(result.known_after[chess.G1],'K')

    def test_promotion_updates_known_occupancy(self):
        view=partial({'e1':'K','a7':'P'},['a8'])
        result=certify(view,True,'a7a8n',('a7a8n',))
        self.assertEqual(result.known_after[chess.A8],'N')

    def test_actual_private_views_and_referee_attack_oracle(self):
        # Full enumeration is inexpensive on these separate synthetic fixtures.
        fens=['4r1k1/8/8/8/8/8/4R3/4K3 w - - 0 1',
              '4k3/8/8/r4pPK/8/8/8/8 w - f6 0 1',
              '4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1',
              '4k3/8/8/8/8/8/1P6/4K3 w - - 0 1']
        for fen in fens:
            board=FowBoard(fen);side=board.turn;view=observation(board,side)
            moves=tuple(m.uci() for m in fow_moves(board))
            for uci in moves:
                result=certify(view,side,uci,moves)
                other=board.copy(stack=False);other.push_uci(uci)
                true_attackers=set(chess.square_name(s) for s in other.attackers(not side,other.king(side)))
                self.assertTrue(set(result.attackers)<=true_attackers)
                for s,c in enumerate(result.known_after):
                    if c!='?':self.assertEqual(c,other.piece_at(s).symbol() if other.piece_at(s) else '-')

    def test_reject_invalid_inputs_and_do_not_mutate(self):
        view=partial({'e1':'K','a2':'P'},['a3']);original=view
        certify(view,True,'a2a3',('a2a3',));self.assertEqual(view,original)
        for args in [(view,True,'a2a4',('a2a3',)),(view[:-1],True,'a2a3',('a2a3',)),(view,1,'a2a3',('a2a3',))]:
            with self.assertRaises(ValueError):certify(*args)


if __name__=='__main__':unittest.main()
