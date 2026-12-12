"""Independent post-decision witness/identity review; truth never enters actor."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
import chess
from referee import FowBoard,fow_moves,observation

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(fen):return FowBoard(fen).fen(en_passant='xfen')

def check(witness,feature):
    target,initial,path=witness;board=FowBoard(initial);side=feature['side']=='white'
    start=feature['checkpointPly'];finish=feature['targetPly']
    assert len(path)==finish-start and observation(board,side)==feature['observations'][start]
    for ply,action in enumerate(path,start+1):
        move=chess.Move(action[0],action[1],promotion=action[2] or None)
        assert move in list(fow_moves(board))
        if (ply%2==1)==side:assert move.uci()==feature['ownMoves'][str(ply)]
        board.push(move);assert observation(board,side)==feature['observations'][ply]
    assert key(board.fen(en_passant='fen'))==key(target)

def endangered(fen,move):
    board=FowBoard(fen);side=board.turn;action=chess.Move.from_uci(move)
    assert action in list(fow_moves(board));board.push(action)
    king=board.king(side)
    return any(reply.to_square==king for reply in fow_moves(board)) if king is not None else True

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);a=parser.parse_args();review=read(a.plan)
    with compute_slot(review['id']):
        for path,digest in review['hashes'].items():assert sha(ROOT/path)==digest,path
        plan=read(ROOT/review['studyPlan']);out=ROOT/plan['output']
        before=read(out/'inputs-before.json');after=read(out/'inputs-after.json')
        for name,digest in before.items():assert after[name]==digest
        # Remote native receipts are preserved; locally rehash available inputs
        # and the archived source, without claiming to hash absent Linux wheels.
        local_pins=0
        for name,digest in after.items():
            path=ROOT/name
            if path.is_file():assert sha(path)==digest;local_pins+=1
            elif name.startswith(plan['build']+'/source/'):
                archived=out/'source-snapshot'/Path(name).relative_to(plan['build']+'/source')
                assert sha(archived)==digest;local_pins+=1
        original=ROOT/plan['source']/'fow_rust/src/bounded.rs'
        assert original.read_bytes()==(out/'source-snapshot/fow_rust/src/bounded.rs').read_bytes()
        contracts=read(out/'contracts/result.json');assert contracts['passed'] and contracts['knownFailureRegression']['passed']
        gate=read(out/'gate.json');rows=[];checked=0;mutation_rejected=False
        for index,case in enumerate(plan['cases']):
            feature=read(ROOT/case['private']);replay=read(ROOT/case['sourceReplay']);side=feature['side'];color=side=='white'
            assert feature['observations']==[f[side] for f in replay['frames'][:feature['targetPly']+1]]
            assert feature['ownMoves']=={str(f['ply']):f['move'] for f in replay['frames'][1:feature['targetPly']+1] if (f['ply']%2==1)==color}
            witnesses=read(out/f'case-{index}/witnesses.json')
            for witness in witnesses:check(witness,feature);checked+=1
            if witnesses and not mutation_rejected:
                damaged=json.loads(json.dumps(witnesses[0]));damaged[2][0]=[0,0,0]
                try:check(damaged,feature)
                except AssertionError:mutation_rejected=True
                else:raise AssertionError('illegal witness mutation accepted')
            endpoints=read(out/f'case-{index}/witness-endpoints.json');queue=read(out/f'case-{index}/queue-endpoints.json')
            assert endpoints==[w[0] for w in witnesses]
            comparison=gate['comparisons'][index]
            assert comparison['additionalPublishedWorlds']==len(set(endpoints)-set(queue))
            for arm in comparison['arms'].values():
                assert arm['work']<=2000000 and len(arm['calls'])<=8
                assert all(r['seconds']<1.05 for r in arm['calls'])
            # ONLY now reconstruct actual states and inspect the already-chosen
            # historical action. These are descriptive, post-decision labels.
            actual=FowBoard()
            for frame in replay['frames'][1:feature['targetPly']+1]:actual.push(chess.Move.from_uci(frame['move']))
            actual_placement=actual.board_fen();placements={FowBoard(f).board_fen() for f in endpoints}
            original_rows=[json.loads(s) for s in (ROOT/case['sourceMetrics']).read_text().splitlines()]
            original_row=next(r for r in original_rows if r['ply']==feature['targetPly'])
            historical_roots=original_row['roots'];historical_fens=[x if isinstance(x,str) else x['fen'] for x in historical_roots]
            rows.append(dict(case=case['id'],witnesses=len(witnesses),distinctPlacements=len(placements),
                distinctAncestors=len({w[1] for w in witnesses}),actualPlacementRecovered=actual_placement in placements,
                historicalCurrentWorlds=original_row['currentWorlds'],historicalRootSamples=len(historical_fens),
                historicalAction=original_row['move'],immediateDangerWitnesses=sum(endangered(f,original_row['move']) for f in endpoints),
                placementsAbsentFromHistoricalRootSamples=len(placements-{FowBoard(f).board_fen() for f in historical_fens}),
                originalPublishedSetFullyLogged=original_row['currentWorlds']==len(historical_fens)))
        assert mutation_rejected
        result=dict(passed=True,localRehashedPins=local_pins,remotePrePostPins=len(after),
            fullSuffixWitnessesChecked=checked,corruptedWitnessRejected=True,rows=rows,
            mechanismGatePassed=gate['passed'],strengthEvidence=False,truthOnlyAfterWitnessValidation=True)
        target=ROOT/review['output'];target.mkdir(exist_ok=False)
        (target/'review.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
