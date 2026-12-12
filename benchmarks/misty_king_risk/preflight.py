"""Oracle parity, atomic cancellation and fixed-work cost; no playing policy."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text());a.output.mkdir(parents=True,exist_ok=False)
    import chess,fow_rust
    from referee import FowBoard,fow_moves
    rows=[];checks=[]
    def save(name,value):(a.output/name).write_text(json.dumps(value,indent=2)+'\n')
    def oracle(fens,moves,side):
        counts=[[0,0] for _ in moves]
        for fen in fens:
            b=FowBoard(fen);legal=set(fow_moves(b))
            for i,move in enumerate(moves):
                if move not in legal:continue
                w=b.copy(stack=False);w.push(move);counts[i][0]+=1
                if w.king(not side) is not None:
                    king=w.king(side);counts[i][1]+=king is None or w.is_attacked_by(not side,king)
        return [tuple(v) for v in counts]
    def scan(fens,moves,side):
        return fow_rust.king_risk_counts(fens,[(m.from_square,m.to_square,m.promotion or 0) for m in moves],side,.05)
    try:
        for case in plan['syntheticFens']:
            board=FowBoard(case['fen']);moves=sorted(fow_moves(board),key=lambda m:m.uci())
            # Include duplicated and nonlegal candidates; output order matters.
            moves += moves[:1]+[chess.Move.from_uci('a1a2')]
            expected=oracle([case['fen']],moves,board.turn)
            actual=scan([case['fen']],moves,board.turn)
            assert actual==expected,(case['name'],actual,expected)
            checks.append(dict(name=case['name'],comparisons=len(moves),passed=True))
        start=chess.STARTING_FEN;move=chess.Move.from_uci('e2e4')
        assert fow_rust.king_risk_counts([start],[(12,28,0)],True,0.) is None
        assert fow_rust.king_risk_counts([start]*1000,[(12,28,0)]*256,True,.00005) is None
        assert scan([start],[move],True)==[(1,0)]
        checks.append(dict(name='zero and mid-scan cancellation discard all counts; later call unchanged',passed=True))
        for fens,moves,side,seconds in [([start]*1001,[],True,.05),([start],[(64,0,0)],True,.05),
            ([start],[(0,1,1)],True,.05),([start],[],True,.051),([start],[],True,float('nan')),
            ([start],[],False,.05)]:
            try:fow_rust.king_risk_counts(fens,moves,side,seconds)
            except ValueError:pass
            else:raise AssertionError('invalid input accepted')
        checks.append(dict(name='hard input bounds and side validation',passed=True))
        for file in plan['privateCases']:
            d=json.loads((ROOT/file).read_text());moves=[chess.Move.from_uci(x) for x in d['legalMoves']]
            expected=[(d['risk'][x]['used'],d['risk'][x]['dangerous']) for x in d['legalMoves']]
            reference=oracle(d['selectedFens'],moves,d['side']);assert reference==expected
            times=[]
            for _ in range(plan['repetitions']):
                started=time.monotonic();actual=scan(d['selectedFens'],moves,d['side']);times.append(time.monotonic()-started)
                assert actual==expected,(file,'native/oracle mismatch or incomplete scan')
            rows.append(dict(file=file,worlds=len(d['selectedFens']),moves=len(moves),seconds=times,
                medianSeconds=statistics.median(times),maxSeconds=max(times),exactParity=True))
            save('private-cases.json',rows)
        save('checks.json',checks)
        # Registered cost gate includes every repeat, not the fastest case.
        all_times=[x for r in rows for x in r['seconds']]
        passed=max(all_times)<=plan['maximumScanSeconds']
        save('gate.json',dict(passed=passed,syntheticComparisons=sum(c.get('comparisons',0) for c in checks),
            privateComparisons=sum(r['worlds']*r['moves'] for r in rows),maximumSeconds=max(all_times),
            medianSeconds=statistics.median(all_times),rule='Exact parity, atomic cancellation, every scan <=20ms',
            strengthEvidence=False,gamesAuthorized=False))
    except BaseException as exc:
        save('checks.json',checks);save('failure.json',dict(error=repr(exc),strengthEvidence=False));raise


if __name__=='__main__':main()
