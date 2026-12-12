"""Exact small-support parity with queued own actions and interruption."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=('parent','off','fused'),required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.arm!='parent':sys.path.insert(0,str(ROOT/plan['build']/'native'))
    import chess,fow_rust
    from referee import FowBoard,fow_moves
    from fow_chess.observation import observation_from_transition
    from benchmarks.misty_own_fusion.ledger import Enumerator
    results=[];attempts=0;rejections=0;interrupted=0;special=set()
    def make(fen,side):return Enumerator(side,plan['structuralSeed'],[fen],fuse_own=a.arm=='fused')
    def finish(e):
        nonlocal attempts,rejections
        end=time.monotonic()+5.
        while not e.native.finished() and time.monotonic()<end:e.native.advance(1.,4096)
        assert e.native.finished() and not e.native.stats()[4]
        assert e.native.audit_queue() and e.native.batch_stats()[1]<=32
        if a.arm!='parent':
            x,y=e.native.fusion_stats();attempts+=x;rejections+=y
        return sorted(e.native.get_by_index(list(range(e.size))))
    for fen in plan['syntheticFens']:
        start=FowBoard(fen)
        # All first moves, then all legal own replies; this includes promotions,
        # castling and en passant without choosing examples by test outcome.
        for first in fow_moves(start):
            middle=start.copy(stack=False);middle.push(first)
            if middle.king(True) is None or middle.king(False) is None:continue
            side=middle.turn
            for second in fow_moves(middle):
                final=middle.copy(stack=False);final.push(second)
                e=make(fen,side)
                first_obs=observation_from_transition(start,middle,side)
                second_obs=observation_from_transition(middle,final,side)
                e.update_opp_move(first_obs);e.update_own_move(second,second_obs)
                before=e.native.stats();assert e.native.advance(0.,4096)==0 and before==e.native.stats()
                support=finish(e);assert support
                # A second execution forces queued observations into a partially
                # serviced stream, then uses one-unit calls for every step.
                if len(results)%11==0:
                    tiny=make(fen,side);tiny.update_opp_move(first_obs);tiny.native.advance(1.,1)
                    tiny.update_own_move(second,second_obs)
                    stop=time.monotonic()+5.
                    while not tiny.native.finished() and time.monotonic()<stop:tiny.native.advance(1.,1)
                    assert finish(tiny)==support;interrupted+=1
                if middle.is_castling(second):special.add('castling')
                if second.promotion:special.add('promotion')
                if middle.is_en_passant(second):special.add('en-passant')
                results.append(dict(fen=fen,first=first.uci(),second=second.uci(),support=support))
    # Explicitly contradictory own command: same already-received observations,
    # but no possible mover can make the claimed move.
    b=FowBoard();m=chess.Move.from_uci('e2e4');mid=b.copy();mid.push(m)
    n=chess.Move.from_uci('e7e5');fin=mid.copy();fin.push(n)
    e=make(b.fen(),False);e.update_opp_move(observation_from_transition(b,mid,False))
    e.update_own_move(chess.Move.from_uci('a1a8'),observation_from_transition(mid,fin,False))
    assert finish(e)==[]
    assert special=={'castling','promotion','en-passant'},special
    if a.arm=='fused':assert attempts>0 and rejections>0
    else:assert attempts==rejections==0
    encoded=json.dumps(results,sort_keys=True,separators=(',',':')).encode()
    result=dict(passed=True,arm=a.arm,cases=len(results),interruptionCases=interrupted,
        specials=sorted(special),supportSha256=hashlib.sha256(encoded).hexdigest(),
        fusedAttempts=attempts,fusedRejections=rejections,defaultEnabled=False,capacity=262144)
    (a.output/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':main()
