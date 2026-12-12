"""Postgame verification of private attack proposals with the real board and repetition ledger."""
from collections import Counter
from pathlib import Path
import sys
from statistics import median
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,fow_moves,observation,outcome,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.forcing_lines.initiative import Initiative
from benchmarks.submission_composition.study import read,save,sha


def certificate(board,reps,script):
    attacker=board.turn
    def visit(board,depth):
        ended=outcome(board,reps)
        if ended:
            return ended[0]==('1-0' if attacker else '0-1')
        if board.turn==attacker:
            if depth//2>=len(script) or not script[depth//2]:
                return False
            menu=[m for m in fow_moves(board) if m.uci()==script[depth//2]]
            if not menu:
                return False
        else:
            menu=fow_moves(board)
        for m in menu:
            acting=board.turn
            board.push(m)
            k=position_key(board)
            reps[k]+=1
            king=board.king(not attacker)
            forces=acting!=attacker or (king is not None and board.is_attacked_by(attacker,king))
            result=forces and visit(board,depth+1)
            reps[k]-=1
            board.pop()
            if not result:
                return False
        return True
    return visit(board,0)


def exposes(board,reps,uci):
    hero=board.turn
    board.push_uci(uci)
    k=position_key(board)
    reps[k]+=1
    result=outcome(board,reps)
    reps[k]-=1
    board.pop()
    return bool(result and result[0]==('0-1' if hero else '1-0'))


def audit(p):
    out=ROOT/p['output']
    local=ROOT/'results/local-attacking-plans-qualification-2026-11-17-v1'
    lib=local/'initiative.so'
    assert sha(lib)==read(local/'qualification.json')['library']
    engine=Initiative(lib)
    seals=read(out/'sealed.json')
    stats={};changes=[];opportunities=[];times=[];validation_times=[]
    for i,meta in enumerate(p['metadata']):
        dst=out/f'game-{i:03d}/decisions.json'
        assert sha(dst)==seals[str(i)]
        records=read(dst)
        private=read(ROOT/p['inputs'][i])
        assert len(records)==len(private['rows'])
        rows={r['ply']:r for r in records}
        replay=read(ROOT/meta['source']/'replay.json')
        opening=tuple(f['move'] for f in replay['frames'][1:9])
        s=stats.setdefault(meta['panel'],Counter())
        s['games']+=1
        board=FowBoard()
        reps=Counter({position_key(board):1})
        for ply,frame in enumerate(replay['frames']):
            if ply:
                board.push_uci(frame['move'])
                reps[position_key(board)]+=1
            if ply not in rows:
                continue
            r=rows[ply]
            assert r['move']==replay['frames'][ply+1]['move'] and board.turn==(meta['color']=='white')
            view=observation(board,board.turn)
            assert view==private['observations'][ply]
            fen=board.fen(en_passant='fen',promoted=True)
            oracle=engine.plans([fen],view,r['move'])
            assert oracle['live']==1
            candidate=oracle['candidate'];native=oracle['control']
            exists=bool(candidate[0]) and certificate(board,reps,candidate)
            original_wins=bool(native[0]) and certificate(board,reps,native)
            s['turns']+=1;s['actualWinAvailable']+=exists;s['nativeFirstWins']+=original_wins
            times.append(r['discoverySeconds'])
            if 'assessed' in r:
                s['checkedWiderBelief']+=1
                s['emptyValidation']+=r['assessed'][0]['live']==0
                validation_times.append(r['validationSeconds'])
            if exists and not original_wins:
                opportunities.append(dict(panel=meta['panel'],game=i,ply=ply,original=r['move'],script=candidate,
                                 private=r['offer'],chosen=r['chosen'],source=meta['source'],ending=replay['reason'],
                                 result=replay['result']))
            if r['chosen']==r['move']:
                continue
            committed=certificate(board,reps,r['commit'])
            alternatives=engine.plans([fen],view,r['chosen'])['control']
            chosen_wins=bool(alternatives[0]) and certificate(board,reps,alternatives)
            danger=exposes(board,reps,r['chosen']) and not exposes(board,reps,r['move'])
            s['changes']+=1;s['scriptProved']+=committed;s['changeInWinningFirstMoves']+=int(chosen_wins)-int(original_wins)
            s['newKingLosses']+=danger
            changes.append(dict(panel=meta['panel'],game=i,ply=ply,opening=opening,source=meta['source'],original=r['move'],
                                chosen=r['commit'],actualCommittedWin=committed,alternativeWin=chosen_wins,
                                originalWin=original_wins,newKingLoss=danger,estimate=r['assessed']))
    for panel,s in stats.items():
        s['changedOpenings']=len({tuple(c['opening']) for c in changes if c['panel']==panel})
    s=stats['transfer']
    passed=s['changedOpenings']>=4 and 3*s['scriptProved']>=2*s['changes'] and s['changeInWinningFirstMoves']>0 and not s['newKingLosses']
    return dict(seal=sha(out/'sealed.json'),panels=stats,passed=passed,changes=changes,opportunities=opportunities,
                medianScanMs=median(times)*1000,medianValidationMs=median(validation_times)*1000 if validation_times else None)


if __name__=='__main__':
    p=read(sys.argv[1])
    with compute_slot('verify private attack plans with real replay positions and repetition history'):
        result=audit(p)
        f=ROOT/p['output']/'playing-opportunity-audit.json'
        if f.exists():assert read(f)==result
        else:save(f,result)
        print(result['panels'],result['passed'])
