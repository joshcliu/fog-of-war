"""Reproducible local FoW arena; agents receive only their own observations.

The evaluator owns full state. It uses the unmodified MIT rules, visibility and
terminal checks, and accounts for observation-processing time on each clock.
This is an in-process research harness, not the server's process sandbox.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'agent'), str(ROOT/'vendor/mit-starter')]
import chess
import baseline
from referee import FowBoard, fow_moves, observation, outcome, position_key, make_frame
from policy import Agent
from uniform_random import ObservationTracker


class CaptureAgent:
    """Adapter for the published baseline.py capture ranking, without truth."""
    def __init__(self, side, seed):
        self.side, self.rng = side, random.Random(seed)
        self.tracker = ObservationTracker(side)
        self.last_metrics = {}
    def observe(self, view):
        self.tracker.observe(view)
    def choose(self):
        board, moves = baseline.candidates(self.tracker.current, self.side, self.tracker.rights)
        values = {1:1, 2:3, 3:3, 4:5, 5:9, 6:100}
        def score(move):
            target = board.piece_at(move.to_square)
            return (values[target.piece_type]*10 if target else 0) + (values[move.promotion]*5 if move.promotion else 0) + self.rng.random()
        return max(moves, key=score) if moves else None
    def record_move(self, move):
        self.tracker.record_move(move)


def factory(name, side, seed, particles):
    if name == 'capture':
        return CaptureAgent(side, seed)
    mode = 'belief' if name in ('belief','uniform-prior','zero-risk') else name
    return Agent(side, seed, mode=mode, particles=particles,
                 risk_weight=0 if name == 'zero-risk' else 150,
                 opponent_prior='uniform' if name == 'uniform-prior' else 'capture')


def play(white_name, black_name, white_seed, black_seed, particles=256,
         max_plies=1000, base=180., increment=2.):
    board = FowBoard()
    agents = [factory(white_name, True, white_seed, particles),
              factory(black_name, False, black_seed, particles)]
    clocks, pending = [base,base], [0.,0.]
    repetitions = Counter({position_key(board):1})
    times, metrics = [[],[]], [[],[]]
    replay = {'white':white_name,'black':black_name,'result':'*','reason':'In progress',
              'timeControl':{'baseSeconds':base,'incrementSeconds':increment},
              'frames':[make_frame(board,clocks)]}
    for ply in range(max_plies+1):
        terminal = outcome(board,repetitions)
        if terminal:
            replay['result'],replay['reason'] = terminal
            break
        if ply == max_plies:
            replay.update(result='1/2-1/2',reason='Move limit reached')
            break
        for i, agent in enumerate(agents):
            view = observation(board,i==0)
            started = time.perf_counter()
            agent.observe(view)
            pending[i] += time.perf_counter()-started
        i = 0 if board.turn else 1
        agent = agents[i]
        started = time.perf_counter()
        move = agent.choose()
        if move is not None:
            agent.record_move(move)
        elapsed = pending[i] + time.perf_counter()-started
        pending[i] = 0.
        clocks[i] -= elapsed
        times[i].append(elapsed)
        metrics[i].append(dict(agent.last_metrics))
        failure = 'Time forfeit' if clocks[i] < 0 else ('Illegal move' if move not in fow_moves(board) else None)
        if failure:
            replay.update(result='0-1' if i==0 else '1-0',reason=failure,failedSide='white' if i==0 else 'black')
            break
        board.push(move)
        clocks[i] += increment
        repetitions[position_key(board)] += 1
        replay['frames'].append(make_frame(board,clocks,move.uci()))
    replay['moveSeconds'] = times
    replay['metrics'] = metrics
    return replay


def bootstrap_pairs(records):
    groups = {}
    for record in records:
        groups.setdefault(record['seed'],[]).append(record['score'])
    means = [sum(scores)/len(scores) for scores in groups.values()]
    if len(means) < 2 or len(set(means)) == 1:
        return None  # A degenerate bootstrap is not evidence of zero uncertainty.
    rng = random.Random(91823)
    draws = sorted(sum(rng.choice(means) for _ in means)/len(means) for _ in range(2000))
    return [draws[49],draws[1949]]


def summarize(records):
    scores = [r['score'] for r in records]
    moves = [x for r in records for x in r['candidateMoveSeconds']]
    moves.sort()
    diagnostics = [m for r in records for m in r['candidateMetrics']]
    return {'games':len(records),'wins':scores.count(1.),'draws':scores.count(.5),
            'losses':scores.count(0.),'score':sum(scores)/len(scores),
            'pairedBootstrap95':bootstrap_pairs(records),
            'failures':sum(r['failure'] is not None for r in records),
            'kingExposureLosses':sum(r['score']==0 and r['reason']=='King capturable' for r in records),
            'meanMoveSeconds':sum(moves)/max(1,len(moves)),
            'p95MoveSeconds':moves[min(len(moves)-1,int(.95*len(moves)))] if moves else 0,
            'maxMoveSeconds':max(moves,default=0),
            'depletedMoveFraction':sum(m.get('depleted',False) for m in diagnostics)/max(1,len(diagnostics))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = ['belief','visible','random','capture','uniform-prior','zero-risk']
    parser.add_argument('--candidate', choices=options, default='belief')
    parser.add_argument('--opponent', choices=options, default='capture')
    parser.add_argument('--pairs', type=int, default=4)
    parser.add_argument('--seed', type=int, default=1)
    parser.add_argument('--particles', type=int, default=256)
    parser.add_argument('--max-plies', type=int, default=1000)
    parser.add_argument('--base-time',type=float,default=180.)
    parser.add_argument('--increment',type=float,default=2.)
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    if args.pairs < 1 or args.particles < 1 or args.max_plies < 1:
        parser.error('pairs, particles, and max-plies must be positive')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    output = args.output or ROOT/'results'/f'{stamp}-{args.candidate}-vs-{args.opponent}'
    output.mkdir(parents=True,exist_ok=False)
    records=[]
    sources={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
             for folder in ('agent','benchmarks') for p in (ROOT/folder).glob('*.py')}
    config={**vars(args),'output':str(output),'sourceSha256':sources,
            'commit':subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,text=True).stdout.strip(),
            'harness':'MIT rules, observation-only in-process agents; not a sandbox'}
    for seed in range(args.seed,args.seed+args.pairs):
        for color in ('white','black'):
            names=(args.candidate,args.opponent) if color=='white' else (args.opponent,args.candidate)
            seeds=(2*seed,2*seed+1) if color=='white' else (2*seed+1,2*seed)
            replay=play(*names,*seeds,args.particles,args.max_plies,args.base_time,args.increment)
            i=0 if color=='white' else 1
            score=.5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if i==0 else '0-1'))
            name=f'{seed}-{color}.json'
            (output/name).write_text(json.dumps(replay)+'\n')
            record={'seed':seed,'color':color,'score':score,'result':replay['result'],
                    'reason':replay['reason'],'failure':replay.get('failedSide'),
                    'plies':len(replay['frames'])-1,'candidateMoveSeconds':replay['moveSeconds'][i],
                    'candidateMetrics':replay['metrics'][i],'replay':name}
            records.append(record)
            summary=summarize(records)
            (output/'summary.json').write_text(json.dumps({'config':config,'summary':summary,'games':records},indent=2)+'\n')
            print(f'{seed} {color}: {score:g}, {record["reason"]}, {record["plies"]} plies',flush=True)
    print(json.dumps(summarize(records),indent=2),flush=True)
    print(output,flush=True)
    if any(r['failure'] for r in records):
        raise SystemExit(1)


if __name__=='__main__':
    main()
