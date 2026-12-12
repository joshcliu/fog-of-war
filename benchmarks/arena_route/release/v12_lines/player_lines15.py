"""Keep a legal reply ready while a persistent native v5 worker catches up."""
import argparse
from collections import deque
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time


class Worker:
    def __init__(self, args, role, side):
        self.proc = subprocess.Popen([args.brain,role,side,str(args.seed),args.engine,str(args.rounds)],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.buf = bytearray()
        self.stopped = False
        if self.proc.stdout.readline() != b'READY\n':
            raise RuntimeError(f'{role} startup failed')

    def send(self, wire):
        # At most one outstanding request and less than 512 bytes per message.
        self.proc.stdin.write(wire)

    def read(self, end):
        while b'\n' not in self.buf:
            left = end-time.monotonic()
            if left<=0 or not select.select([self.proc.stdout],[],[],min(left,10000))[0]:
                return None
            data=os.read(self.proc.stdout.fileno(),65536)
            if not data:
                raise RuntimeError('native worker exited')
            self.buf.extend(data)
        line, _, tail = self.buf.partition(b'\n')
        self.buf=tail
        return json.loads(line)

    def children(self):
        # Only our own worker and its UCI children. Remain in the referee's
        # process group so terminal cleanup and between-turn isolation cover all.
        p=Path(f'/proc/{self.proc.pid}/task')
        ids=set()
        for t in p.glob('*/children'):
            try: ids.update(map(int,t.read_text().split()))
            except FileNotFoundError: pass
        return ids

    def pause(self):
        os.kill(self.proc.pid,signal.SIGSTOP)
        os.waitpid(self.proc.pid,os.WUNTRACED)
        for pid in self.children():
            try: os.kill(pid,signal.SIGSTOP)
            except ProcessLookupError: pass
        self.stopped=True

    def resume(self):
        if self.stopped:
            for pid in self.children():
                try: os.kill(pid,signal.SIGCONT)
                except ProcessLookupError: pass
            os.kill(self.proc.pid,signal.SIGCONT)
            self.stopped=False

    def close(self):
        if self.proc.poll() is None:
            self.resume()
            self.proc.stdin.close()
            try: self.proc.wait(timeout=1)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()


# ---- Opening lines (FOW_OPENING_LINES=1) -------------------------------------------------------------------
# A handful of scripted first moves that put the queen on a line to the enemy king from a square the opponent
# usually cannot see: the a4-e8 or a5-e1 diagonal once the opponent's d-pawn has left it, or the e-file behind a
# pawn exchange. If the opponent's reply leaves the king capturable the referee ends the game; if not, the queen
# stands on a sound square and the search takes over. Every move is checked against our own view (the squares a
# piece passes must be seen empty) and the line is dropped for good the first time a condition fails.
#
# FOW_LINE_VETO=t (0 = off; needs worker fast69 or later): the scripted move is first put to the worker as a
# proposal with the turn. The worker searches as usual and its king check reports the chance of losing the king
# at once after the proposed move (lineRisk) and after the safest move (lineRiskLeast). The move is played only
# if the first exceeds the second by less than t; otherwise the worker's own move is played and the line ends.
# A scripted move that leaves the king in a check we cannot see (1.d4 c5 2.Qd2 e6 3.Qe3 Qa5 4.c4, lost thirteen
# times in thirteen in runs/v12rc4-against-rc3) is no longer played. t = 0.03 is the worker's own trade in the
# opening (FOW_KING_OPENING_AVERSION=10: a chance r of losing the king costs 11 r of value) for a line whose
# continuation is worth about 0.3 of value; at 0.005 the veto also stopped line q's 4.c4 against v11, where two
# unseen black moves leave ...c6 and ...Qa5 possible on 0.4% of the boards (read as 1.1%).
FILES = 'abcdefgh'


def at(view, square):
    return view[FILES.index(square[0]) + 8 * (int(square[1]) - 1)]


def clear(view, squares):
    return all(at(view, s) == '-' for s in squares.split())


# v12-lines15 (a trial; with FOW_LINES_OFF unset nothing changes): telling the opponent by its clock. Nine or ten
# of the top-20 teams take the same time over their first two moves in every game (public replays, 2026-12-02 to
# 12-06, live versions; analysis/arena_fingerprints.py and arena_identify.py: 153 of 153 games of those teams fall
# inside their own range). SIGNS has the ones a second or more from everybody else: (first move from, to),
# (second move from, to), seconds. Foggy Fischer (5.03) and duck (5.09) are one class. The teams that answer at
# once (Team 319, Next, HYPOTHERMIA, sillygeese, Knight Vision, and Farsight when it plays from its table) cannot
# be told apart by time and are left out, and so is Crimson Fog (3.64-3.91), whose times Farsight's own fall
# into as White (22 of 63 games). With these five classes no saved game of another team is given a name after two
# moves; after one move Strongly Invisible and Greek Gift are in a few (12 of 247). Our own family reads
# 8.25-8.37 and 7.88-7.96 on Sketch5.
SIGNS = {
    'dcb': ((10.00, 10.00), (10.00, 10.00)),      # Decent Chess Bot v7
    'gravel': ((15.04, 15.07), (15.04, 15.07)),   # Gravel Road v18
    'fogitos': ((8.25, 8.27), (7.90, 7.94)),      # Fogitos v10 to v12
    'jesters': ((7.60, 7.62), (7.42, 7.44)),      # 2jesters1king v6
    'ffduck': ((5.02, 5.11), (5.04, 5.11)),       # Foggy Fischer v19, duck v26
}
# Allowed below and above a range: our estimate of the opponent's time runs late rather than early.
SLACK = (0.15, 0.35)


def team_of(seconds, black):
    """The team whose signature the opponent's first moves fit, if exactly one does; None before a move is timed.

    seconds: our estimates of its time over its first moves (play()). When we are Black the first of them also
    holds the other bot's start-up and is an upper bound: alone it has to fit; with a second time, the second has
    to fit and the first must not be too short."""
    if not seconds:
        return None
    below, above = SLACK
    fits = []
    for name, ((a1, b1), (a2, b2)) in SIGNS.items():
        first = a1 - below <= seconds[0] <= b1 + above
        if len(seconds) == 1:
            ok = first
        else:
            ok = a2 - below <= seconds[1] <= b2 + above and (first or (black and seconds[0] > b1))
        if ok:
            fits.append(name)
    return fits[0] if len(fits) == 1 else None


class OpeningLines:
    # v12-rc7: White plays qd only. In the two 400-game runs against v11 (v12-rc3, v12-rc6; 2026-12-05) line q
    # scored 75% of 192 games and a3 64% of 208: a3 never springs once Black has a pawn on c6 (half the games) and
    # loses the queen on a4 to a bishop on d7 it cannot see. qd is q with two more branches (see white_move).
    # v12-rc8: Black plays ea, line e whose queen goes to a5 only when a white pawn stood ready to retake on d5.
    # v12-rc9: White plays qh and Black eb, with FOW_LINE_GUARD=1. The earlier lines each played a move our view
    # could not vouch for. qd (v12-rc8) left the a5-e1 diagonal open from 3.Qe3 on: 1.d4 d5 2.Qd2 c6 3.Qe3 Qa5
    # 4.c4 loses the king, the veto reads the chance at about 1% and lets the move through, and Magnus RLsen
    # played ...d5, ...c6, ...Qa5 in the arena (runs/v12lines4-against-gap: 30 White games lost of 30). A piece
    # on d2 before the c-pawn (qb, qn) keeps the king and loses the line: v11 plays ...e6 in answer to the pawn
    # it sees on c4, and with a quiet move first it plays ...g6 and ...Bg7 (runs/v12lines4-screen-v11). ql keeps
    # the queen on d2 until the pawns are exchanged and holds the king, but puts the queen on e3 only after the
    # exchange, when v11 has a move to shut the file (runs/v12lines8-screen-v11: 68%). qc, qf and qg
    # (v12-lines10) have the queen on e3 before the exchange again, with the diagonal shut first; qg scored best
    # (runs/v12lines10-screen-v11: 69.0%; ql 64.0%) and qh is qg with three changes its lost games asked for
    # (see white_move). ea's 3...Qa5 without the exchange lands on a square whose attackers (a queen on a4, a
    # queen or bishop on d2) we cannot see; eb leaves it out.
    # qm, a3, q, qd, qb, qn, e, ea, b, a4 and d stay for studies; g2, h2, g3, g4, n3, n4, b3, k and (White) t, u
    # are orders for the test opponents, as are h6, g5, f5, q4 and nf (v12-gap4).
    # v12-lines13 (studies only; the defaults are still rc9's): qi is qh with an answer to 1...c5 (2.d5 and, after
    # 2...e6, 3.Nc3 and 4.Nxd5; see white_move); c4 is 1.c4 and then the search; ec is eb without the queen's move
    # (the line ends after 3...exd5; also the order Knight Vision plays against us, for a test opponent).
    # v12-lines14: four changes to qh from analysis/lines_exhaust.py, which plays every Black order against the
    # line (through six Black moves: no order takes the king from a square we could not see; 23 take it with a
    # queen we do see, 297 win the queen). (1) A man seen on our first two ranks ends any line: the script went
    # on after ...Qxf2 and ...Qxe2 and left the refusal to the veto. (2) No push 6.d5 with a man seen on c5: a
    # bishop there takes the queen on e3 once the pawn has left d4. (3) After the push is taken by a piece the
    # line ends: 7.Qe4 stood next to a queen on d5 or in front of a knight on f6, neither of which we see (203
    # orders). (4) No 7.Qd3 with a knight seen on c5 or e5. What stays, because no view of ours shows it: a
    # knight reaching f5 by e7 while our queen is on e3 (20 orders), a bishop on b5 or a6 against 7.Qd3 (32), a
    # bishop on b6 against the push (1). And the wrapper now estimates the opponent's seconds a move (play()).
    WHITE = (('qh', 1.),)
    BLACK = (('eb', 1.),)
    # The man that shuts the a5-e1 diagonal on d2 once the queen has left it, and its move.
    BLOCK = {'qb': ('c1d2', 'b'), 'qn': ('b1d2', 'n')}
    # FOW_LINE_GUARD=1: after our first move a scripted move is proposed only while the squares our home pawns on
    # the a, b, f, g and h files look at are all seen empty. A man that has come there (a knight on g4 hitting the
    # queen on e3, a bishop on g5 behind which ...e6 would lose the queen, a bishop on b4) shows as an unseen square,
    # the search knows of it from the belief, and a scripted move would not: the veto reads the king's risk only.
    HOME = {True: 'a3 a4 b3 b4 f3 f4 g3 g4 h3 h4', False: 'a6 a5 b6 b5 f6 f5 g6 g5 h6 h5'}

    def __init__(self, side, seed):
        import random
        self.white = side[0] == 'w'
        # FOW_LINE_WHITE / FOW_LINE_BLACK: one line ("q") or a mix with shares ("a3:1,q:1"); unset, the mix above.
        mix = self.WHITE if self.white else self.BLACK
        spec = os.environ.get('FOW_LINE_WHITE' if self.white else 'FOW_LINE_BLACK', '')
        if spec == 'none':
            mix = ()
        elif spec:
            mix = tuple((name, float(share or 1)) for name, _, share in (part.partition(':') for part in spec.split(',')))
        pick = random.Random(seed ^ 0x5EED11E5).random() * sum(share for _, share in mix)
        self.line = None
        for name, share in mix:
            self.line = name
            if pick < share:
                break
            pick -= share
        self.own = []
        self.active = self.line is not None
        self.guard = os.environ.get('FOW_LINE_GUARD', '0') == '1'
        self.seen_d4 = False
        self.pawn_retakes = False
        self.seen_e6 = False

    def mine(self, view, square, piece):
        return at(view, square) == (piece.upper() if self.white else piece.lower())

    def propose(self, views):
        """The line's next move if its conditions hold in the current view, else None (and the line ends).

        views: what the referee sent this turn, the view after our own last move (from the second turn on) and the
        view now."""
        if not self.active:
            return None
        view = views[-1]
        # A white pawn on d4 seen at any time, also right after our own move, before White's reply moved it on.
        self.seen_d4 = self.seen_d4 or any(at(x, 'd4') == 'P' for x in views)
        # Black, after ...exd5: a white pawn seen on c4 or e4 from our pawn on d5, before it retook.
        self.pawn_retakes = self.pawn_retakes or (not self.white and bool(self.own) and self.own[-1] == 'e6d5'
                                                  and any(at(x, s) == 'P' for x in views for s in ('c4', 'e4')))
        if self.guard and self.own and not clear(view, self.HOME[self.white]):
            self.active = False
            return None
        near = view[:16] if self.white else view[48:]
        if self.own and any(x.islower() if self.white else x.isupper() for x in near):
            self.active = False
            return None
        # White, after cxd5: a black pawn seen on e6 from our pawn on d5, before it was taken.
        self.seen_e6 = self.seen_e6 or (self.white and bool(self.own) and self.own[-1] == 'c4d5'
                                        and any(at(x, 'e6') == 'p' for x in views))
        move = self.white_move(view) if self.white else self.black_move(view)
        if move is None:
            self.active = False
        return move

    def played(self, move):
        if self.active:
            self.own.append(move)

    def file_shot(self, v):
        """Queen on e3, the e-file seen empty up to a pawn on e6, and a pawn on d5 for that pawn to retake on."""
        return (self.mine(v, 'e3', 'q') and self.mine(v, 'c4', 'p') and clear(v, 'e4 e5')
                and at(v, 'e6') == 'p' and at(v, 'd5') == 'p')

    def file_push(self, v):
        """Our c-pawn was taken on c4 (so d5 is empty) and Black has a pawn on e6: the d-pawn offers itself on d5.

        Taking it with the e-pawn opens the e-file to the queen on e3 exactly as in file_shot."""
        return (self.mine(v, 'e3', 'q') and self.mine(v, 'd4', 'p') and not self.mine(v, 'c4', 'p')
                and clear(v, 'd5 e4 e5') and at(v, 'e6') == 'p')

    def white_move(self, v):
        n, own, line = len(self.own), self.own, self.line
        if line == 'c4':
            # 1.c4 and then the search: v11 scored 61% of 23 games with it against top-20 teams and 41% of 51 with 1.d4.
            return 'c2c4' if n == 0 and self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
        benoni, line = line == 'qi', 'qh' if line == 'qi' else line
        if n == 0:
            return 'd2d4' if self.mine(v, 'd2', 'p') and clear(v, 'd3 d4') else None
        if benoni and own[0] == 'd2d4' and (own[1:2] == ['d4d5'] or (n == 1 and at(v, 'c5') == 'p')):
            # qi against 1...c5 (seen from the pawn on d4): 2.d5 and, if Black's e-pawn comes to e6 (seen from d5),
            # 3.Nc3 and 4.Nxd5 when it takes. Our search plays 3.e4 there, which opens the e-file in front of our
            # king after ...exd5 (v11 lost at once to ...Qa5; with the defence it retakes with the queen and is a
            # move behind). In the arena v11 and rc9 lost 8 games of 8 after 1.d4 c5, six of them to Knight
            # Vision's 2...e6 3...exd5 4...Be7; Knight Vision and Farsight themselves answer that order with
            # 3.Nc3 and 4.Nxd5. The e-pawn stays at home and the knight shuts the a5-e1 diagonal until it takes.
            if n == 1:
                return 'd4d5' if self.mine(v, 'd4', 'p') and clear(v, 'd5') else None
            if n == 2:
                ready = self.mine(v, 'd5', 'p') and at(v, 'e6') == 'p' and self.mine(v, 'b1', 'n') and clear(v, 'c3')
                return 'b1c3' if ready else None
            if n == 3 and own[2] == 'b1c3':
                return 'c3d5' if self.mine(v, 'c3', 'n') and at(v, 'd5') == 'p' else None
            return None
        if own[0] != 'd2d4' or not (self.mine(v, 'd4', 'p') or own[-1] == 'd4d5' or (line == 'qh' and own[-1] == 'd4c5')):
            return None
        if line in ('ql', 'qm'):
            # The queen stays on d2, where it shuts the a5-e1 diagonal and sees a5, b4 and c3, until the pawns
            # have been exchanged on d5; only then does it go to e3, with those three squares seen empty, and if
            # the king is not there to take, the bishop shuts the diagonal on d2 at once. No scripted move is
            # played with the diagonal open and a queen possibly on it. Against q and qd: the pawn on e6 is not
            # seen before the exchange, and after ...exd5 Black has one move in which it may happen to block.
            # ql: 2.Qd2 3.c4 4.cxd5 5.Qe3 6.Bd2. qm: 2.c4 3.Qd2 4.cxd5 5.Qe3 6.Bd2. Both only against 1...d5.
            # The queen goes to e3 only if a pawn was seen on e6 from our pawn on d5 before it was taken: we do
            # not see what retook, and a knight on d5 (...Nf6xd5) would take the queen on e3. While the queen is
            # on d2 a knight on e4 would hit it; e4 shows as unseen from the e-pawn then, and the line ends.
            # A bishop on h6 (after ...g6) would hit it too: the diagonal d2-h6 must be seen empty.
            if any(at(v, s).islower() for s in ('a5', 'b4', 'c3')) or (n < 5 and not clear(v, 'e3 e4 f4 g5 h6')):
                return None
            queen_d2 = self.mine(v, 'd2', 'q')
            if n == 1 and line == 'ql':
                return 'd1d2' if self.mine(v, 'd1', 'q') and clear(v, 'd2') and at(v, 'd5') == '?' else None
            if n == 1:
                return 'c2c4' if self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') and at(v, 'd5') == '?' else None
            if n == 2 and line == 'ql':
                if queen_d2 and at(v, 'c5') == 'p':
                    return 'd4c5'
                return 'c2c4' if queen_d2 and self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
            if n == 2:
                return 'd1d2' if self.mine(v, 'd1', 'q') and clear(v, 'd2') and self.mine(v, 'c4', 'p') else None
            if 'c2c4' not in own[1:3] or 'd1d2' not in own[1:3]:
                return None
            if n == 3:
                return 'c4d5' if queen_d2 and self.mine(v, 'c4', 'p') and at(v, 'd5') == 'p' else None
            if n == 4:
                # Our pawn has been taken on d5 (the square in front of the d-pawn is occupied again).
                return 'd2e3' if own[3] == 'c4d5' and self.seen_e6 and queen_d2 and at(v, 'd5') == '?' else None
            if n == 5:
                return 'c1d2' if own[4] == 'd2e3' and self.mine(v, 'e3', 'q') and self.mine(v, 'c1', 'b') and clear(v, 'd2') else None
            return None
        if line == 'qc':
            # qd's moves in an order that never opens the a5-e1 diagonal: 2.Qd2 3.c4 4.Nc3 5.Qe3 6.cxd5. The queen
            # shuts the diagonal on d2 and sees a5, b4 and c3 until the knight shuts it on c3, and only then goes
            # to e3. Unlike ql the queen stands on e3 before the exchange, so it is Black's own ...exd5 that opens
            # the file (no move in which to block), and the pawn on e6 is seen from e3 before the c-pawn takes.
            # The knight also sees d5: a man that is not a pawn there ends the line. Against qd: one move more,
            # and the c-pawn shows itself at move three, two moves before it takes.
            queen_d2 = self.mine(v, 'd2', 'q')
            if n == 1:
                return 'd1d2' if self.mine(v, 'd1', 'q') and clear(v, 'd2') and at(v, 'd5') == '?' else None
            if n < 5 and (not queen_d2 or any(at(v, s).islower() for s in ('a5', 'b4', 'c3'))
                          or not clear(v, 'e3 e4 f4 g5 h6')):
                return None
            if n == 2:
                if at(v, 'c5') == 'p':
                    return 'd4c5'
                return 'c2c4' if self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
            if own[2] != 'c2c4':
                return None
            if n in (3, 4) and (not self.mine(v, 'c4', 'p') or at(v, 'c5') == 'p' or at(v, 'e5').islower()):
                # Our pawn taken on c4, or a pawn come to c5 or e5: the queen stays on d2 and the search plays.
                return None
            if n == 3:
                return 'b1c3' if self.mine(v, 'b1', 'n') and clear(v, 'c3') else None
            if own[3] != 'b1c3' or not self.mine(v, 'c3', 'n'):
                return None
            if n == 4:
                return 'd2e3' if at(v, 'd5') == 'p' else None
            if n == 5:
                if own[4] != 'd2e3' or any(at(v, s).islower() for s in ('f4', 'g5', 'h6')):
                    return None
                if self.file_shot(v):
                    return 'c4d5'
                return 'd4d5' if self.file_push(v) else None
            return None
        if line in ('qf', 'qg', 'qh'):
            # qd with the diagonal shut on d2 before a queen can stand on a5, and the c-pawn still at move four:
            # 2.Qd3 3.Nd2 (qf) or 3.Bd2 (qg) 4.c4 5.Qe3 6.cxd5. After 1...d5 a queen needs two more moves to
            # reach a5, so it cannot be there before our fourth move, and the man is on d2 at the third. Black
            # sees the c-pawn at the same move as in qd and answers it with the same view (v11: ...e6); the move
            # more than qd is the queen's, after that answer. The bishop on d2 also sees a5, b4 and c3 and, until
            # the queen stands on e3, f4, g5 and h6; the knight sees none of them.
            # qh is qg after its screen (runs/v12lines10-screen-v11, 100 White games), with three changes, each for
            # a branch that lost there. (1) After 2...c5 seen: 3.dxc5 and 4.Bd2, whatever Black plays (qd's answer;
            # the bishop meets a check from a5 and sees the queen that gives it), instead of 3.Bd2 and ...cxd4 with
            # a move gained on the queen (7 games, 29%). (2) After 4...dxc4 the line ends and the search retakes;
            # 5.Qe3 and the push 6.d5 a move later scored 17% of 12 games (the queen or the knight took the pawn).
            # The push stays for ...dxc4 a move later, with the queen already on e3, as in qd. (3) After 6.cxd5,
            # if the pawn is taken and the pawn on e6 still stands, the queen steps back to d3: v11 retook with
            # the knight in 14 games (18%; always with ...c5 played), which hits the queen from a square we do not
            # see, and the search left it there three times.
            block, man = ('b1d2', 'n') if line == 'qf' else ('c1d2', 'b')
            if n == 1:
                return 'd1d3' if self.mine(v, 'd1', 'q') and clear(v, 'd2 d3') and at(v, 'd5') == '?' else None
            if n < 5:
                # The queen on d3: a bishop or queen seen on one of its diagonals, a man on e4, a knight on c5 or e5.
                if not self.mine(v, 'd3', 'q') or at(v, 'e4').islower() or at(v, 'c5') == 'n' or at(v, 'e5') == 'n':
                    return None
                if any(at(v, s) in ('b', 'q') for s in ('f5', 'g6', 'h7', 'b5', 'a6')):
                    return None
                if line == 'qh' and at(v, 'f5') == 'n':
                    # A knight on f5 (...e6, ...Ne7, ...Nf5) takes the queen that comes to e3; the queen on d3 sees it.
                    return None
            if n == 2 and line == 'qh' and at(v, 'c5') == 'p':
                return 'd4c5'
            if n == 2 or (n == 3 and own[2] == 'd4c5'):
                return block if self.mine(v, block[:2], man) and clear(v, 'd2') else None
            if own[2] != block or not self.mine(v, 'd2', man):
                return None
            if line != 'qf' and any(at(v, s).islower() for s in ('a5', 'b4', 'c3')):
                return None
            if n == 3:
                if at(v, 'c5') == 'p' or at(v, 'e5').islower():
                    return None
                return 'c2c4' if self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
            if own[3] != 'c2c4':
                return None
            if n == 4:
                # Also after ...dxc4, which hits the queen: it steps to where it was going, and from there sees e6.
                if line != 'qf' and not clear(v, 'f4 g5 h6'):
                    return None
                if line == 'qh' and not self.mine(v, 'c4', 'p'):
                    return None
                return 'd3e3' if clear(v, 'e3') and not at(v, 'e5').islower() else None
            if n == 5:
                if own[4] != 'd3e3' or any(at(v, s).islower() for s in ('f4', 'g5', 'h6')):
                    return None
                if self.file_shot(v):
                    return 'c4d5'
                return 'd4d5' if self.file_push(v) and not at(v, 'c5').islower() else None
            if n == 6:
                # qh. Our pawn was taken on d5 and the king was not there to take. With the pawn still on e6 it was
                # not the e-pawn that took: a knight on d5 hits the queen, and nothing of ours sees that square
                # (runs/v12lines10-screen-v11: ...Nf6xd5 and ...Nxe3 four times in qf's first 33 White games,
                # the search having played 7.dxc5). The queen steps back to d3, where it also covers c2; if a pawn
                # or the queen took, that costs a move. After the push (a black pawn stands on c4 and hits d3)
                # it goes to e4 instead, which covers c2 as well and looks at the pawn on c4.
                if line != 'qh' or not (self.mine(v, 'e3', 'q') and not self.mine(v, 'd5', 'p') and at(v, 'e6') == 'p'):
                    return None
                if own[5] == 'c4d5':
                    return 'e3d3' if clear(v, 'd3') and at(v, 'c5') != 'n' and at(v, 'e5') != 'n' else None
                # v12-lines14: after the push the search moves the queen (rc9 played 7.Qe4 here).
                return None
            return None
        if line == 't':
            # 2.Bg5, behind which a scripted ...e6 loses the queen on d8. For the test opponent only.
            return 'c1g5' if n == 1 and self.mine(v, 'c1', 'b') and clear(v, 'd2 e3 f4 g5') else None
        if line == 'u':
            # 2.c3 3.Qa4 whatever Black does: the queen that takes a queen coming to a5. For the test opponent only.
            if n == 1:
                return 'c2c3' if self.mine(v, 'c2', 'p') and clear(v, 'c3') else None
            return 'd1a4' if n == 2 and self.mine(v, 'd1', 'q') and clear(v, 'c2 b3 a4') else None
        if line in ('q', 'qd', 'qb', 'qn'):
            # The queen first, by d2 to e3, and only then the c-pawn. Only against 1...d5 (d5 no longer seen: our
            # pawn cannot step there): the line needs a pawn on d5 to take, and after 1...c5 or 1...c6 the queen
            # that leaves d2 opens the a5-e1 diagonal to a queen that can already reach a5.
            if n == 1:
                return 'd1d2' if self.mine(v, 'd1', 'q') and clear(v, 'd2') and at(v, 'd5') == '?' else None
            if n == 2 and line != 'q' and self.mine(v, 'd2', 'q') and at(v, 'c5') == 'p':
                # 2...c5 seen. The e-file plan is over: the veto refuses 4.c4 once a queen can reach a5 (v12-rc6:
                # three times in three) and ...cxd4 then gains a move on the queen (q: 14 games, 36%). The pawn is
                # taken instead; our queen on d2 shuts the diagonal to e1 and takes a queen that comes to a5.
                return 'd4c5'
            if n == 2:
                return 'd2e3' if self.mine(v, 'd2', 'q') and clear(v, 'e3') else None
            if own[2] != 'd2e3':
                return None
            if line in self.BLOCK:
                # qb, qn: the queen on e3 has opened the diagonal a5-e1 behind it, and a queen that comes to a5
                # (after ...c6) is seen by nothing of ours. One move goes to shutting it on d2 before the c-pawn
                # leaves c2; from then on no scripted move is played with that diagonal open. The bishop also
                # sees a5, b4 and c3: a black man there ends the line and the search answers it.
                block, man = self.BLOCK[line]
                if n == 3:
                    return block if self.mine(v, 'e3', 'q') and self.mine(v, block[:2], man) and clear(v, 'd2') else None
                if own[3] != block or not self.mine(v, 'd2', man) or any(at(v, s).islower() for s in ('a5', 'b4', 'c3')):
                    return None
                n -= 1
            if n == 3:
                return 'c2c4' if self.mine(v, 'e3', 'q') and self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
            if n == 4:
                if self.file_shot(v):
                    return 'c4d5'
                # qd: after 4...dxc4 line q had nothing left (36 of 192 games, 33%); in 16 of them Black's pawn
                # already stood on e6.
                return 'd4d5' if line != 'q' and self.file_push(v) else None
            return None
        if n == 1:
            if line == 'a3':
                return 'c2c3' if self.mine(v, 'c2', 'p') and clear(v, 'c3') else None
            return 'c2c4' if self.mine(v, 'c2', 'p') and clear(v, 'c3 c4') else None
        queen_home = self.mine(v, 'd1', 'q')
        if n == 2 and line == 'a3':
            # d5 no longer seen means our pawn cannot step there: the d-file in front of the king has been left
            return 'd1a4' if queen_home and at(v, 'd5') == '?' and clear(v, 'c2 b3 a4') else None
        if n == 2:
            to_a4 = 'd1a4' if queen_home and clear(v, 'c2 b3 a4') else None
            if not self.mine(v, 'c4', 'p'):
                # Our c-pawn was taken, so the d-pawn has left d7: the check from a4, and the pawn back after it.
                return to_a4
            if at(v, 'd5') != 'p':
                return None
            if line == 'a4':
                return to_a4
            return 'd1b3' if queen_home and clear(v, 'c2 b3') else None
        if n == 3 and line == 'b' and own[2] == 'd1b3':
            return 'b3e3' if self.mine(v, 'b3', 'q') and clear(v, 'c3 d3 e3') else None
        if n == 3 and line == 'a4' and own[2] == 'd1a4':
            # A pawn on c6 is all that stands between the queen and e8 once it retakes on d5.
            ready = (self.mine(v, 'a4', 'q') and self.mine(v, 'c4', 'p') and clear(v, 'b5')
                     and at(v, 'c6') == 'p' and at(v, 'd5') == 'p')
            return 'c4d5' if ready else None
        if n == 4 and line == 'b' and own[3] == 'b3e3':
            return 'c4d5' if self.file_shot(v) else None
        return None

    def black_move(self, v):
        n, own = len(self.own), self.own
        if self.line in ('e', 'ea', 'eb', 'ec'):
            if n == 0:
                return 'c7c5' if self.mine(v, 'c7', 'p') and clear(v, 'c6 c5') else None
            if not self.mine(v, 'c5', 'p'):
                return None
            if n == 1:
                # No white pawn seen on d4 after 1...c5 (White opened otherwise): no line to play, the search takes over.
                return 'e7e6' if self.seen_d4 and self.mine(v, 'e7', 'p') and clear(v, 'e6') else None
            queen_ready = self.mine(v, 'd8', 'q') and clear(v, 'c7 b6 a5')
            if n == 2:
                if self.mine(v, 'e6', 'p') and at(v, 'd5') == 'P':
                    return 'e6d5'
                if self.line in ('eb', 'ec'):
                    # eb: no queen sortie without the exchange on d5. From d8 we see none of a4, b4, c3 and d2, and
                    # a queen on a4 (2.c3 or 2.c4 and 3.Qa4: Farsight, Magnus RLsen and Knight Vision play it in
                    # the arena, so far after 1...d5) or a queen or bishop on d2 takes ours on a5.
                    return None
                return 'd8a5' if queen_ready and self.seen_d4 else None
            if self.line == 'ec':
                # ec: the line ends with 3...exd5; the search plays the fourth move.
                return None
            if n == 3 and own[2] == 'e6d5' and self.line == 'eb' and self.mine(v, 'd5', 'p'):
                # eb: our pawn on d5 has not been taken, so White's fourth move is one we know nothing about.
                return None
            if n == 3 and own[2] == 'e6d5':
                # ea: only if a pawn retakes. After 3.e4 exd5 4.exd5 the e-file is open too and v11 lost 203 games
                # in 203; after 3.Nc3 exd5 4.Nxd5 the check is met by Bd2, the queen goes back and the knight
                # stays (20 games, 20%, with the smoke of v12-rc7 24 games and one king lost in 16 plies).
                if self.line in ('ea', 'eb') and not self.pawn_retakes:
                    return None
                return 'd8a5' if queen_ready else None
            return None
        if self.line in ('n3', 'n4', 'b3', 'k', 'h6', 'g5', 'f5', 'q4', 'nf'):
            # After ...d5: the knight to g4, where it hits a queen on e3 (n3), or ...e6 and the bishop to b4 (b3),
            # whatever White does. For the test opponent only.
            # n4: the knight to e4, where it hits a queen on d2. k: ...Nf6, ...e6 and the knight retakes on d5.
            # Against a queen that comes to e3 or d3 (v12-gap4): h6 ...g6 ...Bh6; g5 ...e6 ...Be7 ...Bg5;
            # nf ...e6 ...Ne7 ...Nf5; f5 ...Bf5; q4 ...Qd6 ...Qb4, the check that needs no c-pawn move.
            first = {'n3': ('d7d5', 'g8f6', 'f6g4'), 'n4': ('d7d5', 'g8f6', 'f6e4'), 'b3': ('d7d5', 'e7e6', 'f8b4'),
                     'k': ('d7d5', 'g8f6', 'e7e6', 'f6d5'), 'h6': ('d7d5', 'g7g6', 'f8h6'),
                     'g5': ('d7d5', 'e7e6', 'f8e7', 'e7g5'), 'f5': ('d7d5', 'c8f5'), 'q4': ('d7d5', 'd8d6', 'd6b4'),
                     'nf': ('d7d5', 'e7e6', 'g8e7', 'e7f5')}[self.line]
            if n >= len(first):
                return None
            move = first[n]
            if move == 'f6d5':
                return move if self.mine(v, 'f6', 'n') and at(v, 'd5') == 'P' else None
            path = {'d7d5': 'd6 d5', 'g8f6': 'f6', 'f6g4': 'g4', 'f6e4': 'e4', 'e7e6': 'e6', 'f8b4': 'e7 d6 c5 b4',
                    'g7g6': 'g6', 'f8h6': 'g7 h6', 'f8e7': 'e7', 'e7g5': 'f6 g5', 'c8f5': 'd7 e6 f5', 'd8d6': 'd7 d6',
                    'd6b4': 'c5 b4', 'g8e7': 'e7', 'e7f5': 'f5'}[move]
            return move if at(v, move[:2]).islower() and clear(v, path) else None
        if self.line in ('g2', 'h2'):
            # The queen to a5 at move two behind the c-pawn, whatever White does: 1...c6 2...Qa5 (g2, Magnus RLsen
            # v12 in the arena on 2026-12-06) or 1...c5 2...Qa5 (h2). For the test opponent only.
            if n == 0:
                move = 'c7c6' if self.line == 'g2' else 'c7c5'
                return move if self.mine(v, 'c7', 'p') and clear(v, 'c6' if self.line == 'g2' else 'c6 c5') else None
            if n == 1:
                return 'd8a5' if self.mine(v, 'd8', 'q') and clear(v, 'c7 b6 a5') else None
            return None
        if self.line in ('g3', 'g4'):
            # The order that springs the hole of q and qd, played whatever White does: ...d5, ...c6 and the queen
            # to a5 at move three (g3) or after ...e6 at move four (g4). For the test opponent only.
            if n == 0:
                return 'd7d5' if self.mine(v, 'd7', 'p') and clear(v, 'd6 d5') else None
            if n == 1:
                return 'c7c6' if self.mine(v, 'c7', 'p') and clear(v, 'c6') else None
            if n == 2 and self.line == 'g4':
                return 'e7e6' if self.mine(v, 'e7', 'p') and clear(v, 'e6') else None
            if n == 2 or (n == 3 and self.line == 'g4'):
                return 'd8a5' if self.mine(v, 'd8', 'q') and clear(v, 'c7 b6 a5') else None
            return None
        if n == 0:
            return 'c7c6' if self.mine(v, 'c7', 'p') and clear(v, 'c6') else None
        if n == 1:
            return 'd7d5' if self.mine(v, 'd7', 'p') and clear(v, 'd6 d5') else None
        if n == 2:
            # Our d5 pawn blocked means a man on d4, as a rule the d-pawn, which has then left the diagonal to e1.
            ready = (self.mine(v, 'd8', 'q') and clear(v, 'c7 b6 a5')
                     and self.mine(v, 'd5', 'p') and at(v, 'd4') == '?')
            return 'd8a5' if ready else None
        return None


def wire(seq,actual,forced,bank,end,views):
    wire_end=time.clock_gettime(time.CLOCK_MONOTONIC)+(end-time.monotonic())
    return ('\n'.join([f'{seq} {actual} {forced} {bank:.9f} {wire_end:.9f} {len(views)}',*views])+'\n').encode()


def play(args):
    if input()!='fow':raise ValueError('missing header')
    side,_,increment=input().split()
    increment=float(increment)
    brain=Worker(args,args.role,side)
    standby=Worker(args,'standby',side) if args.role=='candidate' else None
    metrics=open(args.metrics,'a',buffering=1) if args.metrics else None
    lines=OpeningLines(side,args.seed) if standby and os.environ.get('FOW_OPENING_LINES','0')=='1' else None
    veto=float(os.environ.get('FOW_LINE_VETO','0') or 0) if lines else 0.
    queued=deque();busy=None;seq=0;actual=forced='-';views=[]
    # The opponent's seconds a move: the gap between our move and the next turn, less the time the referee charged
    # us beyond what we measured ourselves on our last move (pipes and its own bookkeeping, taken to be the same
    # both ways). Before our first move as Black the gap also holds the other bot's start-up: an upper bound.
    last_bank=last_reply=None;opp=[]
    # FOW_LINES_OFF="team:w,team:b,...": against a team recognised by its clock (SIGNS) our line of that colour
    # ends there and the search plays on. For teams known not to fall for the line; unset, nothing is switched.
    off=set(filter(None,os.environ.get('FOW_LINES_OFF','').split(',')))
    try:
        print('ready',flush=True)
        sent=time.monotonic()
        for raw in sys.stdin:
            line=raw.strip()
            if len(line)==64:views.append(line);continue
            if line.startswith('prefix ') and args.laboratory:
                forced=line.split()[1];continue
            bank=float(line);started=time.monotonic();seq+=1
            # Seconds since our last move (or since 'ready'): the opponent's thinking time as we can measure it.
            waited=started-sent
            lag=max(0.,last_bank+increment-bank-last_reply) if last_bank is not None else 0.
            if seq>1 or side[0]=='b':opp.append(round(max(0.,waited-lag),3))
            team=team_of(opp[:2],side[0]=='b');switched=None
            if lines and lines.active and team and f'{team}:{side[0]}' in off:
                lines.active=False;switched=team
            prefix=forced!='-'
            unlimited=prefix or standby is None
            # Expensive work stops early enough to freeze workers and flush stdout.
            hard=started+(1800 if unlimited else max(0.,bank-min(2.,bank*.25)))
            # The line's next move, if any; with the veto on it travels with the turn as a proposal ("?move").
            proposal=lines.propose(views) if lines and views else None
            asked='?'+proposal if proposal and veto>0 and not prefix else forced
            packet=wire(seq,actual,asked,bank,hard,views)
            if standby:
                standby.send(packet)
                standby_result=standby.read(started+max(.01,bank))
                if standby_result is None:raise RuntimeError('standby unavailable before bank')
                choice=standby_result['choice']
            else:choice=None
            queued.append((seq,packet))
            brain.resume()
            info={};source='deadline';stale=0
            while time.monotonic()<hard:
                if busy is None:
                    busy,request=queued.popleft()
                    brain.send(request)
                answer=brain.read(hard)
                if answer is None:break
                if answer['seq']!=busy:raise RuntimeError('out-of-order reply')
                busy=None
                if answer['seq']!=seq:
                    stale+=1;continue
                info=answer
                if answer['choice']!='-':
                    choice=answer['choice'];source='prefix' if prefix else 'search'
                else:source='empty' if answer.get('empty') else 'searchDeadline'
                break
            if busy is not None:brain.pause()
            if choice is None:raise RuntimeError('plain bot returned no move')
            # A scripted opening move replaces the search's; the worker is told what was played next turn.
            scripted=proposal
            if scripted and veto>0:
                risk,least=info.get('lineRisk'),info.get('lineRiskLeast')
                # No reading (no answer in time, no belief, move unknown to the worker): only our first move is played unread.
                safe=seq==1 if risk is None or least is None else risk-least<veto
                if not safe:
                    lines.active=False;scripted=None;info=dict(info,lineVetoed=proposal)
            if scripted:choice=scripted;source='line'
            if lines:lines.played(choice)
            # Only this action is fed back. A late worker suggestion has no effect.
            actual='-' if prefix or not standby else choice
            forced='-';views=[]
            if lines and (scripted or seq==1):info=dict(info,openingLine=lines.line)
            row=dict(**info,move=choice,decisionSource=source,decision=seq,
                     discardedStale=stale,backlog=len(queued)+int(busy is not None),
                     bank=bank,replySeconds=time.monotonic()-started,waitedSeconds=round(waited,3),
                     clockLag=round(lag,4),opponentSeconds=opp[-1] if opp else None,opponentTeam=team)
            if switched:row['lineOff']=switched
            print('move '+choice,flush=True)
            sent=time.monotonic()
            last_bank,last_reply=bank,sent-started
            if metrics:print(json.dumps(row,separators=(',',':')),file=metrics,flush=True)
    finally:
        if metrics:metrics.close()
        brain.close()
        if standby:standby.close()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--brain',required=True);p.add_argument('--engine',required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--metrics');p.add_argument('--rounds',default=0,type=int)
    p.add_argument('--role',choices=['plain','candidate'],default='candidate');p.add_argument('--laboratory',action='store_true')
    play(p.parse_args())
