import sys
from pathlib import Path
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import chess
from benchmarks.misty_certified_emergency.policy import choose


def view(pieces, empty=()):
    cells = ['?']*64
    for square in empty:
        cells[chess.parse_square(square)] = '-'
    for square, piece in pieces.items():
        cells[chess.parse_square(square)] = piece
    return ''.join(cells)


class EmergencyTests(unittest.TestCase):
    def call(self, v, legal, original, **kwargs):
        return choose(v, True, tuple(legal), original, 'emergency',
                      enabled=True, end=time.monotonic()+.02, **kwargs)

    def test_visible_rook_development_geometry(self):
        v = view({'e1':'K', 'g1':'r', 'h1':'R', 'b3':'P'}, ['f1','e2','b4'])
        move, row = self.call(v, ['b3b4','e1e2','h1g1'], 'b3b4')
        self.assertEqual(move, 'e1e2')
        self.assertTrue(row['changed'])
        self.assertEqual(row['certificates'][0]['attackers'], ('g1',))

    def test_disabled_and_all_nonemergency_sources_preserved(self):
        for enabled, source in [(False,'emergency'), (True,'search'), (True,'search_checkpoint'), (True,'book')]:
            move, row = choose('not inspected', True, (), 'b3b4', source,
                               enabled=enabled, now=lambda: self.fail('timer called'))
            self.assertEqual(move, 'b3b4'); self.assertFalse(row['changed'])

    def test_unknown_ray_does_not_certify(self):
        v = view({'e1':'K','a1':'r','h1':'R'}, ['b1','c1','h2'])
        move, row = self.call(v, ['h1h2'], 'h1h2')
        self.assertEqual(move,'h1h2'); self.assertFalse(row['changed'])
        self.assertEqual(row['certificates'][0]['attackers'], ())

    def test_royal_capture_wins_even_with_own_king_attacked(self):
        v = view({'e1':'K','d3':'n','h1':'R','h8':'k'}, ['h2','h3','h4','h5','h6','h7'])
        move, row = self.call(v, ['h1h2','h1h8'], 'h1h2')
        self.assertEqual(move,'h1h8'); self.assertEqual(row['reason'],'immediate royal capture')

    def test_all_certified_retains_original(self):
        v = view({'e1':'K','d3':'n','h1':'R'}, ['h2','h3'])
        move, row = self.call(v,['h1h2','h1h3'],'h1h2')
        self.assertEqual(move,'h1h2'); self.assertFalse(row['changed'])

    def test_deadline_never_publishes_partial_override(self):
        v = view({'e1':'K','g1':'r','h1':'R','b3':'P'}, ['f1','e2','b4'])
        for calls in range(1, 8):
            ticks = iter([0.]*(calls-1)+[2.]*30)
            move,row = choose(v,True,('b3b4','e1e2','h1g1'),'b3b4','emergency',
                              enabled=True,end=1.,now=lambda:next(ticks))
            self.assertEqual(move,'b3b4'); self.assertFalse(row['completed'])


if __name__ == '__main__':
    unittest.main()
