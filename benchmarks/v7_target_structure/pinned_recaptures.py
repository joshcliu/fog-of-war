"""Audit offers that invite a legal recapture off the defender's king line."""
from collections import Counter
import json
from pathlib import Path

from benchmarks.v7_target_structure import king_forecast as archive
from benchmarks.v7_target_structure.material_replies import chess, referee


ROOT = archive.ROOT
PLAN = ROOT / 'benchmarks/plans/local-v7-pinned-recaptures-2026-11-27-v1.json'
OUT = ROOT / 'results/local-v7-pinned-recaptures-2026-11-27-v1.json'


def inspect(spec, frames):
    board = referee.FowBoard()
    rows = []
    eligible = 0
    for ply, frame in enumerate(frames[1:], 1):
        offer = board.parse_uci(frame['move'])
        was_capture = board.is_capture(offer)
        board.push(offer)
        if ply <= len(spec['opening']) or ply + 1 >= len(frames):
            continue
        defender = board.turn
        king = board.king(defender)
        target = offer.to_square
        offered = board.piece_at(target)
        if offered.piece_type == chess.KING or board.is_attacked_by(not defender, king):
            continue
        # A non-checking offer. Examine direct captures of the moved piece.
        eligible += 1
        pinned = []
        side = 'white' if defender else 'black'
        for move in board.generate_pseudo_legal_moves(to_mask=chess.BB_SQUARES[target]):
            if board.piece_type_at(move.from_square) == chess.KING or not board.is_pinned(defender, move.from_square):
                continue
            board.push(move)
            attackers = list(board.attackers(not defender, king))
            board.pop()
            if attackers:
                assert all(board.piece_type_at(s) in (chess.BISHOP, chess.ROOK, chess.QUEEN) for s in attackers)
                pinned.append(dict(move=move.uci(), hidden=all(frame[side][s]=='?' for s in attackers),
                                   sliders=[chess.square_name(s) for s in attackers]))
        if not pinned:
            continue
        actual = frames[ply + 1]['move']
        taken = next((option for option in pinned if option['move']==actual), None)
        if taken:
            assert ply + 1 == len(frames) - 1
        safe = False
        for move in referee.fow_moves(board):
            board.push(move)
            safe = not board.is_attacked_by(not defender, board.king(defender))
            board.pop()
            if safe:
                break
        rows.append(dict(game=spec['id'], seed=spec['seed'], ply=ply, defender=side, offer=offer.uci(),
                         offered=offered.symbol(), wasCapture=was_capture, legalPinnedTakes=pinned,
                         reply=actual, accepted=bool(taken), acceptedHidden=bool(taken and taken['hidden']),
                         safeReply=safe))
    return eligible, rows


def run():
    p = json.loads(PLAN.read_bytes())
    assert archive.archive.digest(archive.PLAN) == p['rosterSha256']
    roster = json.loads(archive.PLAN.read_bytes())
    cohorts = {}
    for cohort in p['splits']:
        totals = Counter()
        rows = []
        for rel in roster['splits'][cohort]:
            spec_path = ROOT / rel
            for f in (spec_path, spec_path.with_name('replay.json.gz')):
                assert archive.archive.digest(f) == roster['pins'][str(f.relative_to(ROOT))]
            spec, frames = archive.load_game(rel)
            n, events = inspect(spec, frames)
            totals['games'] += 1
            totals['eligiblePlies'] += n
            totals['gamesWithOffer'] += bool(events)
            totals['offers'] += len(events)
            totals['accepted'] += sum(r['accepted'] for r in events)
            totals['avoidableHiddenWins'] += sum(r['acceptedHidden'] and r['safeReply'] for r in events)
            totals['offersWithHiddenOption'] += sum(any(o['hidden'] for o in r['legalPinnedTakes']) for r in events)
            rows.extend(events)
        cohorts[cohort] = dict(counts=totals, events=rows)
    archive.archive.write(OUT, dict(protocol=archive.archive.digest(PLAN),source=archive.archive.digest(
        Path(__file__).resolve()),cohorts=cohorts))


if __name__ == '__main__':
    run()
