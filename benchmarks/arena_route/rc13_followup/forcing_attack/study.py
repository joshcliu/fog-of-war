"""Postgame census of hidden king attacks that still pay after any immediate escape."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import gzip
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from hidden_recapture.study import VALUE, referee, sources

chess = referee.chess


@contextmanager
def branch(board, repetitions, move):
    board.push(move)
    key = referee.position_key(board)
    repetitions[key] += 1
    try:
        yield
    finally:
        repetitions[key] -= 1
        if repetitions[key] == 0:
            del repetitions[key]
        board.pop()


def capture_gain(board, move):
    victim = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
    return VALUE[victim or 0] + (VALUE[move.promotion] - 1 if move.promotion else 0)


def holds_gain(board, repetitions, move, side, deficit):
    gain = capture_gain(board, move) - deficit
    if gain < 3:
        return False
    win = '1-0' if side else '0-1'
    with branch(board, repetitions, move):
        result = referee.outcome(board, repetitions)
        if result:
            return result[0] == win
        for reply in referee.fow_moves(board):
            cost = capture_gain(board, reply)
            # A quiet move may draw by repetition or the fifty-move rule.
            with branch(board, repetitions, reply):
                result = referee.outcome(board, repetitions)
                if result:
                    if result[0] != win:
                        return False
                elif gain - cost < 3:
                    return False
    return True


def inspect_attack(board, repetitions):
    """Board is after the attack. King-capture takes precedence over all draws."""
    defender = board.turn
    side = not defender
    attackers = board.attackers(side, board.king(defender))
    if not attackers or board.is_attacked_by(defender, board.king(side)):
        return None
    view = referee.observation(board, defender)
    if any(view[sq] != '?' for sq in attackers) or referee.outcome(board, repetitions):
        return None
    win = '1-0' if side else '0-1'
    common = {}
    safe_count = 0
    for reply in referee.fow_moves(board):
        deficit = capture_gain(board, reply)
        with branch(board, repetitions, reply):
            if board.is_attacked_by(side, board.king(defender)):
                continue
            result = referee.outcome(board, repetitions)
            if result:
                if result[0] == win:
                    continue
                return None
            safe_count += 1
            menu = referee.fow_moves(board)
            info = (referee.observation(board, side), tuple(sorted(m.uci() for m in menu)))
            actions = {m.uci() for m in menu
                       if (info not in common or m.uci() in common[info])
                       and holds_gain(board, repetitions, m, side, deficit)}
            if not actions:
                return None
            common[info] = actions
    if safe_count:
        return dict(escapes=safe_count, views=len(common),
                    responses=[dict(view=k[0], menu=k[1], captures=sorted(v)) for k,v in common.items()])
    return None


def audit(game, color):
    frames = game['frames']
    board = referee.FowBoard()
    repetitions = Counter({referee.position_key(board): 1})
    landmarks = []
    for ply, (now, later) in enumerate(zip(frames, frames[1:])):
        move = chess.Move.from_uci(later['move'])
        menu = referee.fow_moves(board)
        if move not in menu:
            raise ValueError(('Illegal archive move', game['id'], ply))
        if board.turn == (color == 'white') and ply // 2 + 1 in (12,22,32,42):
            if now != referee.make_frame(board, now['clocks'], now['move']):
                raise ValueError(('Mismatched frame', game['id'], ply))
            options = {}
            for action in menu:
                with branch(board, repetitions, action):
                    attack = inspect_attack(board, repetitions)
                    if attack:
                        options[action.uci()] = attack
            landmarks.append(dict(ply=ply, played=move.uci(), options=options))
        board.push(move)
        repetitions[referee.position_key(board)] += 1
    final = frames[-1]
    if referee.make_frame(board, final['clocks'], final['move']) != final:
        raise ValueError(('Mismatched final frame', game['id']))
    return landmarks


def run(paths, public):
    counts = defaultdict(Counter)
    cases = {}
    seen = set()
    for panel, slot, color, game in sources(paths, public):
        key = panel + '/' + slot
        if key in seen:
            raise ValueError(('Duplicate game', key))
        seen.add(key)
        events = audit(game, color)
        counter = counts[panel]
        counter['games'] += 1
        counter['landmarks'] += len(events)
        eligible = [e for e in events if e['options']]
        if not eligible:
            continue
        result = game['result']
        if result not in ('1-0','0-1','1/2-1/2'):
            raise ValueError(('Unknown outcome', key, result))
        score = 'draw' if result == '1/2-1/2' else 'win' if (result == '1-0') == (color == 'white') else 'loss'
        missed = [e for e in eligible if e['played'] not in e['options']]
        counter['availablePositions'] += len(eligible)
        counter['playedPositions'] += len(eligible) - len(missed)
        counter['availableGames'] += 1
        if missed:
            counter['missed_' + score] += 1
            counter['missed_' + color] += 1
        cases[key] = dict(result=score, color=color, candidates=eligible)
    expected = {'A3-v10':200,'A3-v9':100,'A3-v8':100,'RC7-v10':179,'RC7-v9':70,'RC7-v8':96,'arena-v10':70}
    if {k:v['games'] for k,v in counts.items()} != expected:
        raise ValueError(('Incomplete census', counts.keys()))
    def nonwins(panel):
        return counts[panel]['missed_draw'] + counts[panel]['missed_loss']
    gate = all(nonwins(p) >= n for p,n in [('A3-v10',10),('RC7-v10',5),('A3-v9',3),('A3-v8',3)])
    return dict(advance=gate, counts=counts, cases=cases,
                sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [*paths,public,HERE/'protocol.json']})


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('output', type=Path)
    cli.add_argument('arena', type=Path)
    cli.add_argument('archives', type=Path, nargs='+')
    args = cli.parse_args()
    report = run(args.archives, args.arena)
    with gzip.open(args.output, 'xt') as stream:
        json.dump(report, stream, separators=(',',':'))
    print(json.dumps(dict(advance=report['advance'], counts=report['counts']), indent=2))
