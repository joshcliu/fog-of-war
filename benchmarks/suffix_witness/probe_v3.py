"""Private-only replay diagnostic. No search or live move selection is run."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]

def save(path,value):
    with Path(path).open('x') as f:json.dump(value,f,indent=2);f.write('\n')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def event(previous,current,white,own,mv=None):
    import chess
    own_symbols='PNBRQK' if white else 'pnbrqk'
    removed=[s for s,(a,b) in enumerate(zip(previous,current)) if a in own_symbols and b not in own_symbols]
    cap=removed[0] if removed else -1
    landing=cap if cap>=0 and current[cap] not in '?-'+own_symbols else -1
    masks=[sum(1<<s for s,c in enumerate(current) if c==piece) for piece in 'PNBRQKpnbrqk']
    move=chess.Move.from_uci(mv) if mv else None
    return [own,(move.from_square,move.to_square,move.promotion or 0) if move else (0,0,0),
        sum(1<<s for s,c in enumerate(current) if c!='?'),masks,cap,landing]

def exact_update(native,ev,white):
    own,mv,vis,masks,cap,landing=ev
    if own:native.update_own_move_obs(white,*mv,vis,*masks)
    else:native.update_opp_move(not white,white,vis,*masks,cap,landing)

def canon(fen):
    import fow_rust
    import chess
    # Inactive EP targets have identical FoW moves/visibility. Keep every
    # pseudo-legal EP right, including captures that leave the king attacked.
    return fow_rust.fen_roundtrip(chess.Board(fen).fen(en_passant="xfen"))

def audit_witness(witness,observations,events,white):
    import chess
    from referee import FowBoard,fow_moves,observation
    target,root,path=witness
    assert len(path)==len(events)
    board=FowBoard(root);assert observation(board,white)==observations[0]
    for action,ev,obs in zip(path,events,observations[1:]):
        move=chess.Move(action[0],action[1],promotion=action[2] or None)
        assert move in list(fow_moves(board)),(move,board.fen())
        if ev[0]:assert tuple(action)==ev[1]
        board.push(move);assert observation(board,white)==obs
    assert canon(board.fen(en_passant='fen'))==target

def contracts(seed):
    import chess
    import fow_rust as native
    from referee import FowBoard,fow_moves,observation
    rng=random.Random(seed);cases=[]
    # Small exhaustive support comparisons include captures/castling/EP/promotion.
    starts=[chess.STARTING_FEN,'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
        '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
        '4k3/P7/8/8/8/8/7p/4K3 w - - 0 1']
    checked=0
    for i in range(16):
        white=bool(i%2);board=FowBoard(starts[i//4]);start=board.fen(en_passant='fen')
        observations=[observation(board,white)];events=[]
        for _ in range(2):
            legal=list(fow_moves(board));move=rng.choice(legal);own=board.turn==white
            board.push(move);obs=observation(board,white)
            events.append(event(observations[-1],obs,white,own,move.uci() if own else None));observations.append(obs)
        expected={canon(start)}
        for ev,obs in zip(events,observations[1:]):
            following=set()
            for fen in expected:
                b=FowBoard(fen)
                for move in fow_moves(b):
                    if ev[0] and (move.from_square,move.to_square,move.promotion or 0)!=ev[1]:continue
                    nxt=b.copy();nxt.push(move)
                    # Observation includes disappeared own pieces; compatible
                    # observation equality implements the capture constraints.
                    if observation(nxt,white)==obs:following.add(canon(nxt.fen(en_passant='fen')))
            expected=following
        fingerprints=[]
        for steps in (1,4096):
            candidate=native.SuffixWitness([start],white,seed+i,4,4096)
            control=native.BoundedBelief([start],white,262144,seed+i)
            for ev in events:candidate.append(*ev);control.append(*ev)
            assert candidate.advance(0,4096)==0 and candidate.size()==0
            try:candidate.append(*events[0])
            except ValueError:pass
            else:raise AssertionError('ledger changed after replay began')
            before=time.monotonic()
            while not candidate.finished():
                candidate.advance(1,steps);assert time.monotonic()-before<20
            while not control.finished():control.advance(1,4096)
            witnesses=candidate.witnesses();got={w[0] for w in witnesses}
            assert got==expected==set(control.get_by_index(list(range(control.size()))))
            for witness in witnesses:audit_witness(witness,observations,events,white);checked+=1
            fingerprints.append(sorted(got))
        assert fingerprints[0]==fingerprints[1]
        cases.append(dict(case=i,worlds=len(expected)))
    return dict(passed=True,cases=cases,independentWitnessReplays=checked,
        interruptedParity=True,frozenLedger=True,defaultBoundedParity=True)

def run(plan,index,out):
    import chess
    import fow_rust as native
    feature=json.loads((ROOT/plan['cases'][index]['private']).read_text())
    white=feature['side']=='white';events=[];observations=feature['observations']
    for ply in range(1,len(observations)):
        own=(ply%2==1)==white
        events.append(event(observations[ply-1],observations[ply],white,own,
            feature['ownMoves'].get(str(ply))))
    # Reconstruct full exact support from private history, never sampled roots.
    # This deliberately expensive preparation is outside the feasibility budget.
    ancestor=native.PEnumState([chess.STARTING_FEN]);started=time.monotonic();counts=[]
    for ev in events[:feature['checkpointPly']]:
        exact_update(ancestor,ev,white);counts.append(ancestor.size())
        assert ancestor.size()<=262144 and time.monotonic()-started<120
    assert ancestor.size()==feature['checkpointWorlds']
    roots=ancestor.all_positions();assert len(roots)==len(set(roots))
    save(out/'checkpoint.json',dict(ply=feature['checkpointPly'],worlds=len(roots),counts=counts,
        seconds=time.monotonic()-started,digest=hashlib.sha256('\n'.join(sorted(roots)).encode()).hexdigest()))
    suffix=events[feature['checkpointPly']:];obs=observations[feature['checkpointPly']:]
    results=[]
    for arm in (['queue','witness'] if index%2==0 else ['witness','queue']):
        started=time.monotonic()
        engine=(native.BoundedBelief(roots,white,262144,plan['seeds'][index]) if arm=='queue' else
            native.SuffixWitness(roots,white,plan['seeds'][index],64,32))
        for ev in suffix:engine.append(*ev)
        preparation=time.monotonic()-started;calls=[];total_work=0
        for call in range(8):
            start=time.monotonic();work=0
            while time.monotonic()-start<1 and not engine.finished() and engine.size()<32 and total_work<2000000:
                budget=max(0,min(.005,1-(time.monotonic()-start)))
                used=engine.advance(budget,min(4096,2000000-total_work));work+=used;total_work+=used
            elapsed=time.monotonic()-start
            assert elapsed<1.05
            calls.append(dict(call=call,seconds=elapsed,work=work,currentWorlds=engine.size(),stats=engine.stats()))
            if engine.finished() or engine.size()>=32 or total_work>=2000000:break
        if arm=='witness':
            witnesses=engine.witnesses()
            for witness in witnesses:audit_witness(witness,obs,suffix,white)
            fens=[w[0] for w in witnesses];save(out/'witnesses.json',witnesses)
        else:
            fens=engine.get_by_index(list(range(engine.size())))
            assert len(fens)<=262144
        from referee import FowBoard,observation
        assert all(observation(FowBoard(fen),white)==obs[-1] for fen in fens)
        save(out/(arm+'-endpoints.json'),fens)
        results.append(dict(arm=arm,initializationSeconds=preparation,calls=calls,worlds=len(fens),
            completed=engine.finished(),work=total_work,elapsed=sum(r['seconds'] for r in calls)))
    save(out/'result.json',dict(passed=True,case=feature['id'],privateOnly=True,arms=results,
        diagnosticOnly=True,strengthEvidence=False))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--index',type=int);p.add_argument('--contracts',action='store_true');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text())
    import fow_rust
    assert Path(fow_rust.__file__).resolve().is_relative_to(ROOT/plan['build']/'native')
    if a.contracts:
        regression=contracts(plan['regressionSeed'])
        result=contracts(plan['contractSeed']);result['knownFailureRegression']=regression
        save(a.output/'result.json',result)
    else:run(plan,a.index,a.output)
