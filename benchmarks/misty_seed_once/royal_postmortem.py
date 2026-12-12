"""Bounded full-board postmortem; never a bot decision or strength benchmark."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.misty_reachability.local import locked_job, save, sha


def board_text(board):
    return ''.join(board.piece_at(i).symbol() if board.piece_at(i) else '-' for i in range(64))


def review(plan):
    replay = json.loads((ROOT/plan['replay']).read_text())
    telemetry = {r['ply']: r for r in map(json.loads, (ROOT/plan['metrics']).read_text().splitlines())}
    frames = replay['frames']
    deadline = time.monotonic()+plan['searchSeconds']
    nodes = 0

    def next_state(board, counts, move):
        nonlocal nodes
        nodes += 1
        if nodes > plan['maxNodes'] or time.monotonic() > deadline:
            raise TimeoutError('Bounded postmortem budget exhausted; no complete claim')
        child = board.copy(stack=False)
        child.push(move)
        next_counts = counts.copy()
        next_counts[position_key(child)] += 1
        return child, next_counts, outcome(child, next_counts)

    def winning_white_reply(board, counts):
        # White needs a legal move after which every Black reply permits an
        # immediate king capture. Repetition and 50-move draws count as escapes.
        assert board.turn == chess.WHITE
        for move in sorted(fow_moves(board), key=lambda m: m.uci()):
            child, child_counts, terminal = next_state(board, counts, move)
            if terminal is not None:
                if terminal[0] == '1-0':
                    return dict(move=move.uci(), terminal=terminal, blackReplies=[])
                continue
            replies = []
            for reply in sorted(fow_moves(child), key=lambda m: m.uci()):
                _, _, result = next_state(child, child_counts, reply)
                if result is None or result[0] != '1-0':
                    break
                replies.append(dict(move=reply.uci(), terminal=result))
            else:
                return dict(move=move.uci(), terminal=None, blackReplies=replies)
        return None

    board = FowBoard()
    assert board_text(board) == frames[0]['board']
    counts = Counter({position_key(board): 1})
    reports = []
    for ply, frame in enumerate(frames):
        if ply:
            move = chess.Move.from_uci(frame['move'])
            assert move in fow_moves(board)
            board.push(move)
            counts[position_key(board)] += 1
        assert board_text(board) == frame['board']
        if ply not in plan['plies']:
            continue
        assert board.turn == chess.BLACK and observation(board, chess.BLACK) == frame['black']
        assert outcome(board, counts) is None
        row = telemetry[ply]
        actions = []
        for move in sorted(fow_moves(board), key=lambda m: m.uci()):
            child, child_counts, terminal = next_state(board, counts, move)
            witness = None if terminal else winning_white_reply(child, child_counts)
            actions.append(dict(move=move.uci(), immediateOutcome=terminal,
                forcedWhiteWinWithinHorizon=(terminal[0] == '1-0') if terminal else witness is not None,
                whiteReplyWitness=witness,
                recordedBeliefRisk=(row['kingGuard'] or {}).get('counts', {}).get(move.uci())))
        reports.append(dict(ply=ply, recordedMove=row['move'], guardInput=(row['kingGuard'] or {}).get('input'),
            guardChanged=(row['kingGuard'] or {}).get('changed'), privateObservation=frame['black'],
            legalActions=len(actions), actions=actions,
            noForcedWhiteWinWithinHorizon=[a['move'] for a in actions if not a['forcedWhiteWinWithinHorizon']]))
        if ply == max(plan['plies']):
            break
    assert [r['ply'] for r in reports] == plan['plies']
    return dict(passed=True, cases=reports, successorNodes=nodes, newGames=0,
        usedRefereeTruth=True, truthUsedForBotDecisions=False, strengthEvidence=False,
        horizon='Black current action, then one White move and every Black reply; immediate referee outcomes at each step.',
        limitations='Full-information postmortem only. No forced win in this horizon does not mean a safe or winning strategy. '
        'Includes official repetition and 50-move rules, but no simulated computation or clock consumption. '
        'Witnesses are not supplied to live policies or used to alter the current cohort.',
        replaySha256=sha(ROOT/plan['replay']))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    if args.check:
        result = review(plan)
        save(ROOT/plan['output']/'audit.json', result)
        print(json.dumps(dict(passed=True, positions=len(result['cases']), nodes=result['successorNodes'])))
        return
    with locked_job(args.plan) as job:
        job.run('review', [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(), '--check'], plan['wallSeconds']-10)


if __name__ == '__main__':
    main()
