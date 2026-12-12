"""Independent legal/private-history and timing review of completed streams.

The actor's native membership counts are source/contract audited, not claimed
to be independently reconstructed from unlogged full control beliefs.
"""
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

def replay(witness,feature,checkpoint,ply):
    target,initial,path=witness;board=FowBoard(initial);white=feature['side']=='white'
    assert len(path)==ply-checkpoint and observation(board,white)==feature['observations'][checkpoint]
    for p,action in enumerate(path,checkpoint+1):
        move=chess.Move(action[0],action[1],promotion=action[2] or None)
        assert move in list(fow_moves(board))
        if (p%2==1)==white:assert move.uci()==feature['ownMoves'][str(p)]
        board.push(move);assert observation(board,white)==feature['observations'][p]
    assert board.fen(en_passant='xfen')==FowBoard(target).fen(en_passant='xfen')

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();review=read(a.plan)
    with compute_slot(review['id']):
        for name,digest in review['hashes'].items():assert sha(ROOT/name)==digest,name
        plan=read(ROOT/review['studyPlan']);folder=ROOT/plan['output'];gate=read(folder/'gate.json')
        assert read(folder/'terminal.json')['failed'] is False
        before=read(folder/'inputs-before.json');after=read(folder/'inputs-after.json');assert before.items()<=after.items()
        local_count=0
        for name,digest in after.items():
            source=ROOT/name
            if not source.is_file() and name.startswith(plan['build']+'/source/'):
                source=folder/'source-snapshot'/Path(name).relative_to(plan['build']+'/source')
            if source.is_file():assert sha(source)==digest,name;local_count+=1
        old=(ROOT/plan['source']/'fow_rust/src/bounded.rs').read_text()
        new=(folder/'source-snapshot/fow_rust/src/bounded.rs').read_text()
        start=new.index('    fn fork_exact_witness(');end=new.index('    fn scheduling_stats(',start)
        assert new[:start]+new[end:]==old
        contracts=read(folder/'contracts/result.json');assert contracts['passed'] and contracts['oldAPIRegression']['passed']
        summary=[];audits=0;corruption_rejected=False
        for index,case in enumerate(plan['cases']):
            feature=read(ROOT/case['private']);original=read(ROOT/case['sourceReplay'])
            frames=original['frames'][:len(feature['observations'])];white=feature['side']=='white'
            assert feature['observations']==[f[feature['side']] for f in frames]
            assert feature['clocks']==[f['clocks'][int(not white)] for f in frames]
            assert feature['ownMoves']=={str(f['ply']):f['move'] for f in frames[1:] if (f['ply']%2==1)==white}
            expected=[p for p in range(len(frames)) if (p%2==0)==white]
            rows=[read(folder/f'case-{index}/ply-{p:03d}.json') for p in expected]
            actual=FowBoard();actual_at={0:actual.board_fen()}
            # Referee truth is introduced only here, after all actors terminate.
            for f in frames[1:]:actual.push(chess.Move.from_uci(f['move']));actual_at[f['ply']]=actual.board_fen()
            found=[];checkpoint_costs=[]
            for row in rows:
                ply=row['ply'];c=row['candidate'];control=row['control']
                clock=feature['clocks'][ply];total=min(max(0.,clock-min(.25,.10*clock)),min(5.,.8*2+max(0.,clock-10.)/50.))
                budget=min(1.75,max(0.,total-1.-.15))
                for arm in (c,control):
                    assert arm['updateBudget']==budget and arm['seconds']<=budget+.05
                    assert arm['seconds']+1e-6>=arm['checkpointSeconds']+arm['recoverySeconds']+arm['appendSeconds']+arm['initializationSeconds']
                if c['checkpointPly'] is not None:
                    origin=next(r['candidate'] for r in rows if r['ply']==c['checkpointPly'])
                    assert origin['stats'][3] and not origin['stats'][4] and origin['currentWorlds']>0
                    assert c['witnessStats'][3]==origin['currentWorlds']
                checkpoint_costs.append(c['checkpointSeconds'])
                for w in c['witnesses']:
                    replay(w,feature,c['checkpointPly'],ply);audits+=1
                    if not corruption_rejected:
                        bad=json.loads(json.dumps(w));bad[2][0]=[0,0,0]
                        try:replay(bad,feature,c['checkpointPly'],ply)
                        except AssertionError:corruption_rejected=True
                        else:raise AssertionError('damaged witness accepted')
                placements={FowBoard(w[0]).board_fen() for w in c['witnesses']}
                assert len(placements)==row['witnessPlacements']
                assert 0<=row['extraPlacements']<=len(placements)
                assert row['candidateEmpty']==(c['currentWorlds']==0 and not c['witnesses'])
                assert row['controlEmpty']==(control['currentWorlds']==0)
                if c['recoveryCall']:found.append(dict(ply=ply,witnesses=len(placements),additional=row['extraPlacements'],truthPresent=actual_at[ply] in placements))
            pairs=[[a['ply'],b['ply']] for a,b in zip(rows,rows[1:]) if all(r['candidate']['recoveryCall'] and r['witnessPlacements']>=16 and r['extraPlacements']>=4 for r in (a,b))]
            bad=[r['ply'] for r in rows if r['candidateEmpty'] and not r['controlEmpty']]
            result=read(folder/f'case-{index}/result.json')
            assert result['consecutiveUsefulPairs']==pairs and result['newEmptyDecisions']==bad
            assert result['recoveryCalls']==sum(r['candidate']['recoveryCall'] for r in rows)<=8
            summary.append(dict(case=case['id'],usefulPairs=pairs,newEmptyDecisions=bad,recovery=found,
                controlEmpty=sum(r['controlEmpty'] for r in rows),candidateEmpty=sum(r['candidateEmpty'] for r in rows),
                maximumCheckpointSeconds=max(checkpoint_costs),maximumUpdateSeconds=result['maximumUpdateSeconds']))
        eligible=sum(len(r['recovery'])>=2 for r in summary);useful=sum(bool(r['usefulPairs']) for r in summary)
        regressions=sum(len(r['newEmptyDecisions']) for r in summary)
        assert gate['passed']==(eligible>=4 and useful>=2 and regressions==0)
        result=dict(passed=True,mechanismGatePassed=gate['passed'],localRehashedPins=local_count,
            remotePrePostPins=len(after),unchangedMainQueueAlgorithm=True,
            witnessTrajectoriesChecked=audits,corruptedWitnessRejected=corruption_rejected,
            rows=summary,strengthEvidence=False,truthOnlyPosthoc=True,
            membershipAudit='Native read-only query source plus exact-support contracts; full control sets not independently reconstructed.')
        out=ROOT/review['output'];out.mkdir(exist_ok=False)
        (out/'review.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))

if __name__=='__main__':main()
