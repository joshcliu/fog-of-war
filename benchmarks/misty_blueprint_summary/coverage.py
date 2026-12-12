"""Attribute saved summary misses using only the two delivered private views."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save


def read(path):return json.loads(Path(path).read_text())


def analyze(plan,out):
    import chess
    from referee import FowBoard,fow_moves,observation
    from benchmarks.misty_blueprint_summary.summary import canonical_move,position_key
    source=ROOT/plan['sourceOutput'];child=read(source/'probe-plan.json');reports=[]
    for index,path in enumerate(child['cases']):
        feature=read(ROOT/path);data=read(source/f'{index}-summary/summary.json')
        result=read(source/f'{index}-summary/result.json')
        side=feature['side']=='white';ply=feature['turns'][0]['ply']
        own=chess.Move.from_uci(feature['ownMoves'][str(ply)])
        next_keys={position_key(fen) for fen in feature['turns'][1]['roots']}
        counts=Counter();compatible=set();positive=set();mass=0.;mismatches=[];raw_differences=[]
        for row in data['paths']:
            board=FowBoard(row['rootFen'])
            assert observation(board,side)==feature['observations'][ply]
            assert own in fow_moves(board);board.push(own)
            own_matches=observation(board,side)==feature['observations'][ply+1]
            reply=canonical_move(chess.Move.from_uci(row['replyAction']),board)
            assert reply in fow_moves(board);board.push(reply)
            raw=position_key(board.fen(en_passant='fen'));actual=position_key(row['fen'])
            native_board=FowBoard(row['fen'])
            # FoW ignores check restrictions. XFEN keeps every pseudo-legal EP
            # capture, including those orthodox chess would reject due to check.
            # An unusable raw EP target changes neither moves nor visibility.
            assert sorted(m.uci() for m in fow_moves(board))==sorted(m.uci() for m in fow_moves(native_board))
            assert all(observation(board,color)==observation(native_board,color) for color in (False,True))
            expected=position_key(board.fen(en_passant='xfen'))
            if raw!=actual:
                raw_differences.append(dict(native=actual,rawReferee=raw,
                    pseudoLegalEpAvailable=board.has_pseudo_legal_en_passant(),
                    movesAndBothObservationsEqual=True))
            if expected!=actual:
                counts['nativeRefereeMismatch']+=1
                mismatches.append(dict(root=row['rootFen'],own=own.uci(),reply=reply.uci(),
                    native=actual,referee=expected,differingFields=[i for i,(a,b) in enumerate(zip(actual.split(),expected.split(),strict=True)) if a!=b]))
                continue
            opponent_matches=observation(board,side)==feature['observations'][ply+2]
            key=position_key(row['fen'])
            if not own_matches:counts['ownObservationRejects']+=1
            elif not opponent_matches:counts['opponentObservationRejects']+=1
            else:
                compatible.add(key)
                if row['mass']<=0:counts['compatibleZeroMassPaths']+=1
                else:
                    positive.add(key);mass+=row['mass']
                    counts['compatiblePositiveInNextRoots' if key in next_keys else 'compatiblePositiveMissingNextRoots']+=1
        assert sum(counts.values())==len(data['paths'])
        if not mismatches:assert positive & next_keys == set(data['summaries']) & next_keys
        reports.append(dict(index=index,id=feature['id'],onPolicy=result['onPolicy'],paths=len(data['paths']),
            counts=dict(counts),compatibleStates=len(compatible),compatiblePositiveStates=len(positive),
            compatiblePositiveStatesMissingNextRoots=len(positive-next_keys),compatibleMass=mass,
            nextRootCoverage=len(positive & next_keys),mismatches=mismatches,rawFenDifferences=raw_differences))
    count=sum(len(r['mismatches']) for r in reports)
    save(out/'audit.json',dict(passed=count==0,cases=reports,paths=sum(r['paths'] for r in reports),
        bothPrivateViewsChecked=count==0,nativeRefereeSuccessorsEqual=count==0,mismatchCount=count,
        successorEquivalence='Complete XFEN, identical legal moves, identical observations for both colors',
        rawFenDifferenceCount=sum(len(r['rawFenDifferences']) for r in reports),actualRefereeBoardsUsed=False,
        newSearches=0,newCases=0,policyChanged=False,strengthEvidence=False,
        limitations='Coverage of existing fixed-work forecasts only. Zero model probability is not impossibility; absence from next sampled roots does not prove exclusion from full belief.'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check',action='store_true')
    a=p.parse_args();plan=read(a.plan)
    if a.check:analyze(plan,ROOT/plan['output']);return
    with locked_job(a.plan) as job:
        job.run('audit',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--check'],plan['wallSeconds']-10)


if __name__=='__main__':main()
