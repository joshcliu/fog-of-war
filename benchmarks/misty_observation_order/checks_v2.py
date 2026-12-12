"""Official one-ply supports and matched fixed-work private-history benchmarks."""
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import time

import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]

import chess
import fow_rust
from referee import FowBoard,fow_moves,observation
from benchmarks.misty_bridge.adapter import PrivateHistory
from fow_chess.p_enum.enumerator import _obs_piece_bitmasks

ROOT=Path(__file__).resolve().parents[2]


def append(ledger,obs,move=None):
    w,b=_obs_piece_bitmasks(obs)
    ledger.append(move is not None,(move.from_square,move.to_square,move.promotion or 0) if move else (0,0,0),
        int(obs.visibility_mask),[*w,*b],-1 if obs.own_capture_square is None else obs.own_capture_square,
        -1 if obs.opp_capture_landing_square is None else obs.opp_capture_landing_square)


def state(ledger):
    fens=ledger.get_by_index(list(range(ledger.size())))
    return dict(stats=ledger.stats(),schedule=ledger.scheduling_stats(),
        outputSha256=hashlib.sha256(json.dumps(sorted(fens)).encode()).hexdigest())


def cases():
    # Development fixtures explicitly include castling, promotion and en passant.
    fens=[chess.STARTING_FEN,'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
          '4k3/P7/8/8/8/8/7p/4K3 w - - 0 1',
          '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
          '4k3/8/8/3p4/2N5/8/8/4K3 b - - 0 1']
    for fen in fens:
        original=FowBoard(fen)
        for mirror in (False,True):
            board=FowBoard(original.mirror().fen(en_passant='fen')) if mirror else original
            for side in (True,False):
                for move in fow_moves(board):
                    after=board.copy(stack=False);after.push(move)
                    history=PrivateHistory(side);history.accept(observation(board,side))
                    obs=history.accept(observation(after,side))
                    yield board,side,move,obs,observation(after,side)


def baseline_fingerprint(seed):
    rows=[]
    for i,(board,side,move,obs,view) in enumerate(cases()):
        ledger=fow_rust.BoundedBelief([board.fen(en_passant='fen')],side,1024,seed+i)
        append(ledger,obs,move if board.turn==side else None)
        while not ledger.finished():ledger.advance(1.,4096)
        rows.append(state(ledger))
    return dict(passed=True,cases=len(rows),digest=hashlib.sha256(json.dumps(rows).encode()).hexdigest())


def exact(plan):
    count=0;interrupted=0
    for i,(board,side,move,obs,view) in enumerate(cases()):
        engines=[fow_rust.BoundedBelief([board.fen(en_passant='fen')],side,1024,plan['exactSeed']+i) for _ in range(2)]
        engines[1].enable_cheap_first()
        for engine in engines:append(engine,obs,move if board.turn==side else None)
        while not engines[0].finished():
            # One-unit calls test every cursor boundary, including zero-time yield.
            before=state(engines[1]);assert engines[1].advance(0.,1)==0;assert state(engines[1])==before
            assert engines[0].advance(1.,1)==engines[1].advance(1.,1)
            assert state(engines[0])==state(engines[1]);interrupted+=1
        assert engines[1].finished()
        expected=set()
        for candidate in ([move] if board.turn==side else fow_moves(board)):
            nxt=board.copy(stack=False);nxt.push(candidate)
            if observation(nxt,side)==view:
                # Observation equality includes every own piece; capture metadata
                # therefore agrees with the originating legal transition.
                expected.add(nxt.board_fen())
        actual={chess.Board(f).board_fen() for f in engines[1].get_by_index(list(range(engines[1].size())))}
        assert actual==expected,(board.fen(),side,move.uci(),actual,expected)
        for engine in engines:assert engine.audit_queue()
        count+=1
    return dict(passed=True,cases=count,interruptedBoundaries=interrupted,officialSupportOracle=True)


def history_ledger(case,seed,enabled):
    data=json.loads((ROOT/case['privateInput']).read_text());side=data['side']
    ledger=fow_rust.BoundedBelief([chess.STARTING_FEN],side,case['capacity'],seed)
    if enabled:ledger.enable_cheap_first()
    history=PrivateHistory(side)
    for row in data['events']:
        obs=history.accept(row['view'])
        if row['ply']:
            move=chess.Move.from_uci(row['ownMove']) if row['ownMove'] else None
            append(ledger,obs,move)
    return ledger


def timing(plan):
    records=[];all_logs=[]
    for index,case in enumerate(plan['timing']['cases']):
        trials=[]
        for repeat in range(plan['timing']['trials']):
            seed=plan['timingSeed']+index*100+repeat
            engines=[history_ledger(case,seed,False),history_ledger(case,seed,True)]
            durations=[None,None];work=[None,None]
            for which in ([0,1] if (repeat+index)%2==0 else [1,0]):
                start=time.perf_counter();done=0
                for _ in range(plan['timing']['callsPerTrial']):
                    done+=engines[which].advance(1.,4096)
                durations[which]=time.perf_counter()-start;work[which]=done
            assert work[0]==work[1] and state(engines[0])==state(engines[1])
            assert work[0]>0 and all(e.audit_queue() for e in engines)
            assert all(e.batch_stats()[2]==0 for e in engines),'One-second slice timed out; fixed-work comparison invalid'
            ratio=durations[0]/durations[1];all_logs.append(math.log(ratio))
            trials.append(dict(seed=seed,parentSeconds=durations[0],candidateSeconds=durations[1],
                workUnits=work[0],speedup=ratio,final=state(engines[0])))
        records.append(dict(id=case['id'],medianSpeedup=statistics.median(t['speedup'] for t in trials),trials=trials))
    rng=random.Random(plan['bootstrapSeed']);boot=[]
    for _ in range(plan['timing']['bootstrapReplicates']):
        means=[statistics.mean(rng.choices([math.log(t['speedup']) for t in c['trials']],k=len(c['trials']))) for c in records]
        boot.append(math.exp(statistics.mean(means)))
    boot.sort();interval=[boot[int(.025*len(boot))],boot[int(.975*len(boot))]]
    geometric=math.exp(statistics.mean(all_logs))
    useful=geometric>=plan['timing']['minimumGeometricSpeedup'] and interval[0]>1. and all(
        c['medianSpeedup']>=plan['timing']['minimumCaseMedian'] for c in records)
    return dict(passed=True,useful=useful,geometricSpeedup=geometric,paired95Interval=interval,cases=records,
        limits='Four development private prefixes; repeated timings do not establish general speed or game strength.')
