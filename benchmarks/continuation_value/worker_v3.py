"""Referee-side private-history continuation and qualification harness."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import resource
import selectors
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.continuation_value.study_v3 import save, sha
from benchmarks.continual_search.startup_admission import startup_slot


def transcript(replay, side, ply):
    observations = {}; moves = {}
    for e in replay['protocol']['events']:
        if e['side'] != side or e['ply'] is None: continue
        n, text = e['ply'], e['text']
        if n <= ply and e['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert n not in observations; observations[n] = text
        if n < ply and e['direction'] == 'output' and text.startswith('move '):
            assert str(n) not in moves; moves[str(n)] = text.split()[1]
    assert sorted(observations) == list(range(ply+1))
    return dict(observations=[observations[n] for n in range(ply+1)], ownMoves=moves)


def restore_referee(replay, ply):
    from referee import FowBoard, fow_moves, observation, position_key, outcome
    board = FowBoard(); repetitions = Counter({position_key(board): 1})
    for n, frame in enumerate(replay['frames'][:ply+1]):
        assert frame['ply'] == n
        if n:
            assert outcome(board, repetitions) is None
            move = board.parse_uci(frame['move']); assert move in fow_moves(board)
            board.push(move); repetitions[position_key(board)] += 1
        assert ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64)) == frame['board']
        for side, key in ((True, 'white'), (False, 'black')):
            assert observation(board, side) == frame[key]
    assert len(board.move_stack) == ply and outcome(board, repetitions) is None
    return board, repetitions, list(replay['frames'][ply]['clocks'])


class Actor:
    def __init__(self, plan, side, seed, folder, admission):
        self.proc = None; self.folder = folder; folder.mkdir(exist_ok=False)
        self.log = (folder/'private-rpc.jsonl').open('x')
        self.err = (folder/'stderr.txt').open('x')
        self.selector = selectors.DefaultSelector()
        command = [str((ROOT/plan['python']).resolve()), '-I', '-S', '-B',
                   str(ROOT/'benchmarks/continuation_value/actor_v3.py'), '--payload', str(ROOT/plan['payload']),
                   '--seed', str(seed), '--metrics', str(folder/'metrics.jsonl')]
        save(folder/'command.json', command)
        try:
            with startup_slot(admission, 2, folder/'startup.jsonl', side, timeout=300):
                self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=self.err, text=True, bufsize=1, cwd=folder)
                self.selector.register(self.proc.stdout, selectors.EVENT_READ)
                self.send(dict(side=side)); ready = self.read(15.)
                assert ready['ready'] and ready['pid'] == self.proc.pid
        except BaseException:
            self.close(); raise

    def send(self, value):
        self.log.write(json.dumps(dict(direction='input', value=value))+'\n'); self.log.flush()
        self.proc.stdin.write(json.dumps(value)+'\n'); self.proc.stdin.flush()

    def read(self, seconds):
        assert self.selector.select(seconds), 'Actor response timeout'
        line = self.proc.stdout.readline()
        assert line, 'Actor exited: '+str(self.proc.poll())
        value = json.loads(line)
        self.log.write(json.dumps(dict(direction='output', value=value))+'\n'); self.log.flush()
        return value

    def call(self, value, timeout=10.):
        self.send(value); return self.read(timeout)

    def close(self):
        if self.proc is not None:
            if self.proc.poll() is None:
                try: self.call(dict(op='close'), 10.); self.proc.wait(timeout=10.)
                except BaseException: self.proc.kill(); self.proc.wait()
            save(self.folder/'exit.json', dict(returncode=self.proc.returncode))
        self.selector.close(); self.err.close(); self.log.close()


def initialize(plan, case, seed, out, admission):
    import chess
    from referee import fow_moves
    replay = json.loads((ROOT/case['replay']).read_text())
    board, reps, clocks = restore_referee(replay, case['ply'])
    actors = []; records = []
    try:
        for index, side in enumerate(('white', 'black')):
            actor = Actor(plan, side, seed+10000*index, out/side, admission); actors.append(actor)
            private = transcript(replay, side, case['ply'])
            assert private['observations'] == [f[side] for f in replay['frames'][:case['ply']+1]]
            assert all(move == replay['frames'][int(ply)+1]['move'] for ply, move in private['ownMoves'].items())
            result = actor.call(dict(op='restore', seconds=120., **private), 125.)
            assert result['observation'] == replay['frames'][case['ply']][side]
            assert result['ply'] == result['endpoint'] == case['ply'] and result['complete']
            if (board.turn == chess.WHITE) == (side == 'white'):
                assert result['legal'] == sorted(m.uci() for m in fow_moves(board))
                assert set(case['actions']) <= set(result['legal'])
            assert result['transcriptSha256'] == case['privateHashes'][side]
            records.append(result)
        assert actors[0].proc.pid != actors[1].proc.pid
        save(out/'restoration.json', records)
        return actors, board, reps, clocks
    except BaseException:
        for actor in actors: actor.close()
        raise


def fixtures():
    from referee import FowBoard, position_key, outcome
    # Repetition counters are reconstructed from the whole prefix, not just FEN.
    b = FowBoard(); reps = Counter({position_key(b): 1})
    for move in ['g1f3','g8f6','f3g1','f6g8']*2:
        b.push_uci(move); reps[position_key(b)] += 1
    assert outcome(b, reps) == ('1/2-1/2', 'Threefold repetition')
    assert outcome(FowBoard(b.fen()), Counter({position_key(b): 1})) is None
    assert outcome(FowBoard('7k/8/8/8/8/8/8/K7 w - - 100 51'), Counter())[1] == '50-move rule'
    assert outcome(FowBoard('7k/8/8/8/8/8/r7/K7 b - - 0 1'), Counter()) == ('0-1','King capturable')
    return dict(passed=True, repetition=True, halfmove=True, kingCapturable=True)


def preflight(plan, case, out, admission):
    records = []
    # Two independent cold reconstructions, same fixed-work seed, both actors.
    for repeat in range(2):
        folder = out/str(repeat); folder.mkdir()
        actors, board, reps, clocks = initialize(plan, case, case['qualificationSeed'], folder, admission)
        try:
            index = 0 if board.turn else 1
            result = actors[index].call(dict(op='play', clock=180., increment=2., iterations=16), 8.)
            row = result['row']
            assert result['move'] in result['legal'] and row['source'] in ('search', 'book')
            assert not row['searchInterrupted'] and not row['error']
            assert result['seconds'] <= row['budgetSeconds']+.25
            assert result['fixedSearch'] is not None or row['source']=='book'
            assert row['source'] == 'book' or row['iterations'] == 16
            save(folder/'timed-guard.json', dict(move=result['move'], guardIncomplete=row['guardIncomplete'],
                 guards=row['guards'], seconds=result['seconds']))
            records.append(dict(fixedSearch=result['fixedSearch'], iterations=row['iterations'], source=row['source'],
                roots=row['roots'], digest=row['digest'], worlds=row['currentWorlds'],
                restore=[json.loads((folder/'restoration.json').read_text())[i]['digest'] for i in range(2)]))
        finally:
            for actor in actors: actor.close()
    assert records[0] == records[1], 'Fixed-work restoration/search not reproducible'
    return dict(passed=True, deterministic=records[0], fixtures=fixtures())


def continuation(plan, case, action, seed, out, admission):
    import chess
    from referee import fow_moves, observation, position_key, outcome, make_frame
    actors, board, reps, clocks = initialize(plan, case, seed, out, admission)
    frames = [make_frame(board, clocks)]; turns = []; result = '*'; reason = 'In progress'; censored = False
    try:
        index = 0 if board.turn else 1
        assert actors[index].call(dict(op='force', move=action))['forced'] == action
        move = chess.Move.from_uci(action); assert move in fow_moves(board)
        board.push(move); reps[position_key(board)] += 1
        # Counterfactual branch is a free forced decision with the ordinary +2s.
        # Both branches inherit identical observed remaining clocks beforehand.
        clocks[index] += 2.; frames.append(make_frame(board, clocks, action))
        while True:
            terminal = outcome(board, reps)
            if terminal: result, reason = terminal; break
            if len(board.move_stack) >= plan['maximumAbsolutePly']:
                censored = True; reason = 'Registered continuation cap'; break
            for actor, side in zip(actors, (True, False)):
                actor.call(dict(op='observe', observation=observation(board, side)))
            index = 0 if board.turn else 1; started = time.monotonic()
            reply = actors[index].call(dict(op='play', clock=clocks[index], increment=2., iterations=None), min(8., clocks[index]+.25))
            elapsed = time.monotonic()-started
            clocks[index] -= elapsed
            assert clocks[index] >= 0, 'Clock failure'
            move = chess.Move.from_uci(reply['move'])
            assert move in fow_moves(board) and reply['legal'] == sorted(m.uci() for m in fow_moves(board))
            assert reply['observation'] == observation(board, board.turn)
            row = reply['row']; assert elapsed <= row['budgetSeconds']+.25, 'Turn overshoot'
            assert not str(row.get('error') or '').startswith('search integrity:'), 'Search integrity failure'
            turns.append(dict(ply=len(board.move_stack), side='white' if board.turn else 'black',
                              elapsedSeconds=elapsed, clockAfterCharge=clocks[index], row=row))
            board.push(move); reps[position_key(board)] += 1; clocks[index] += 2.
            frames.append(make_frame(board, clocks, move.uci()))
        return dict(passed=True, case=case['id'], action=action, seed=seed, result=result,
                    reason=reason, censored=censored, turns=turns, frames=frames,
                    strengthEvidence=False, fixedContinuationPolicy='Frozen v5, cold history reconstruction')
    finally:
        save(out/'partial.json', dict(frames=frames, turns=turns, result=result, reason=reason, censored=censored))
        for actor in actors: actor.close()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True); ap.add_argument('--index', type=int, required=True)
    ap.add_argument('--admission', type=Path, required=True); ap.add_argument('--preflight', action='store_true')
    ap.add_argument('--action'); ap.add_argument('--seed', type=int)
    a = ap.parse_args(); plan = json.loads(a.plan.read_text()); case = plan['cases'][a.index]
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    resource.setrlimit(resource.RLIMIT_AS, (6*1024**3, 6*1024**3))
    try:
        if a.preflight: result = preflight(plan, case, a.output, a.admission)
        else: result = continuation(plan, case, a.action, a.seed, a.output, a.admission)
        save(a.output/'result.json', result)
    except BaseException as exc:
        save(a.output/'failure.json', dict(error=repr(exc))); raise


if __name__ == '__main__': main()
