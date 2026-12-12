"""Fixed private-emergency comparison, with truth read only after sealing."""
import argparse
from collections import Counter, deque
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def prepare(plan,out):
    cases=[]
    for case in [plan['development'],*plan['cases']]:
        replay=json.loads((ROOT/case['replay']).read_text());wire={};own={}
        assert not replay.get('failedSide') and not replay['protocol'].get('truncated')
        for event in replay['protocol']['events']:
            if event['side']!=case['side']:continue
            text,ply=event['text'],event['ply']
            if event['direction']=='input' and len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                assert str(ply) not in wire;wire[str(ply)]=text
            elif event['direction']=='output' and text.startswith('move '):
                assert str(ply) not in own;own[str(ply)]=text.split()[1]
        assert set(map(int,wire))==set(range(max(map(int,wire))+1))
        rows=[json.loads(s) for s in (ROOT/case['metrics']).read_text().splitlines()]
        fields=('ply','move','source','endpoint','digest','budgetSeconds')
        assert len(rows)==len(own)
        cases.append(dict(id=case['id'],gameId=case.get('gameId',case['id']),side=case['side'],wire=wire,own=own,
                          rows=[{key:r[key] for key in fields} for r in rows]))
    save(out/'private.json',cases);save(out/'private-seal.json',dict(sha256=sha(out/'private.json'),refereeBoardsIncluded=False))


def contracts(history,original,plan,out):
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_emergency_exposure.policy import choose,hidden_origins
    legal=history.legal_moves();checks=[]
    off,report=choose(history,legal,original,end=time.monotonic()+.02)
    assert off==original and report['reason']=='disabled';checks.append('default-off parity')
    expired,report=choose(history,legal,original,enabled=True,end=0.,now=lambda:1.)
    assert expired==original and not report['completed'];checks.append('expired policy retains original')
    selected,report=choose(history,legal,original,enabled=True,end=time.monotonic()+.02)
    assert report['completed'] and report['activated'] and selected.uci()=='g8h8'
    assert report['firstKnownSafe']=='g8f7';checks.append('known development: exposure separates two apparent escapes')
    save(out/'development-selection.json',report)
    same,inactive=choose(history,legal,selected,enabled=True,end=time.monotonic()+.02)
    assert same==selected and not inactive['activated'];checks.append('no intervention without certain visible loss')
    # Interrupt after the original has been analyzed; no partially ranked override.
    ticks=iter([0.]*50+[2.]*10000)
    cancelled,partial=choose(history,legal,original,enabled=True,end=1.,now=lambda:next(ticks))
    assert cancelled==original and not partial['completed'];checks.append('midscan cancellation retains original')
    mirror=['?']*64
    for sq,piece in enumerate(history.current):
        mirror[chess.square_mirror(sq)]=piece.swapcase() if piece.isalpha() else piece
    h=PrivateHistory(not history.side);h.accept(''.join(mirror))
    m=chess.Move(chess.square_mirror(original.from_square),chess.square_mirror(original.to_square))
    mirrored,mr=choose(h,h.legal_moves(),m,enabled=True,end=time.monotonic()+.02)
    assert mirrored.uci()=='g1h1' and mr['activated'];checks.append('color reflection')
    board=chess.Board(None);board.set_piece_at(chess.G8,chess.Piece(chess.KING,False))
    board.set_piece_at(chess.F8,chess.Piece(chess.ROOK,False));known={chess.G8,chess.F8}
    origins=hidden_origins(board,known,False)
    assert 'e8' not in origins and 'e7' in origins
    board.remove_piece_at(chess.F8)
    assert 'e8' in hidden_origins(board,known,False)
    assert 'e7' not in hidden_origins(board,known|{chess.E7},False)
    assert not hidden_origins(board,set(range(64)),False)
    checks.append('known blockers, knight sources, known empty squares and no fog')
    # A visible rook through unknown squares is possible, never certain.
    text=['?']*64
    for sq,piece in [(chess.A1,'K'),(chess.A8,'r'),(chess.H2,'P'),(chess.H3,'-')]:text[sq]=piece
    h=PrivateHistory(True);h.accept(''.join(text));move=chess.Move.from_uci('h2h3')
    same,row=choose(h,h.legal_moves(),move,enabled=True,end=time.monotonic()+.02)
    assert same==move and not row['activated'] and row['actions'][0]['possible']==['a8']
    checks.append('unknown visible-attacker ray cannot trigger certain loss')
    # Fully specified synthetic boards isolate EP, castling and promotion updates.
    def full(fen):
        b=chess.Board(fen)
        return ''.join(b.piece_at(s).symbol() if b.piece_at(s) else '-' for s in range(64))
    h=PrivateHistory(True)
    h.accept(full('1k2r3/3p4/8/4P3/8/8/8/R3K2R b KQ - 0 1'))
    h.accept(full('1k2r3/8/8/3pP3/8/8/8/R3K2R w KQ d6 0 2'))
    _,row=choose(h,h.legal_moves(),chess.Move.from_uci('e5d6'),enabled=True,end=time.monotonic()+.02)
    by_move={r['move']:r for r in row['actions']}
    assert row['activated'] and row['completed'] and by_move['e5d6']['certain']==['e8']
    assert not by_move['e1g1']['certain'] and not by_move['e1g1']['hiddenOrigins']
    checks.append('EP discovered attack and castling rook projection')
    for piece in 'qrbn':
        h=PrivateHistory(True);h.accept(full('rn5k/P7/8/8/8/8/8/K7 w - - 0 1'))
        _,row=choose(h,h.legal_moves(),chess.Move.from_uci('a7b8'+piece),enabled=True,end=time.monotonic()+.02)
        assert row['activated'] and row['actions'][0]['certain']==['a8']
    checks.append('all promotion types expose a known rook correctly')
    save(out/'contracts.json',dict(passed=True,checks=checks,strengthEvidence=False))


def select(plan,out):
    import chess
    from fow_chess.p_enum.enumerator import _obs_piece_bitmasks
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_checkpoint_replay.recovery import extend_digest
    from benchmarks.misty_resilience.emergency import choose as rich_choose
    from benchmarks.misty_emergency_exposure.policy import choose
    assert sha(out/'private.json')==json.loads((out/'private-seal.json').read_text())['sha256']
    data=json.loads((out/'private.json').read_text());results=[];total=0;emergencies=0
    # Validate reporting metadata before any policy decision. The previous export
    # omitted gameId and failed at the first emergency while recording its choice.
    declared=[plan['development'],*plan['cases']]
    assert len(data)==len(declared)
    for exported,source in zip(data,declared):
        assert exported['id']==source['id'] and exported['side']==source['side']
        assert exported['gameId']==source.get('gameId',source['id'])
    save(out/'export-contract.json',dict(passed=True,cases=len(data),
                                       reportingMetadataOnly=True,refereeTruthUsed=False))
    for case in data:
        side=case['side']=='white';history=PrivateHistory(side);recent=deque(maxlen=12)
        digest=__import__('hashlib').sha256(b'uci-misty-v5').hexdigest()
        rows={r['ply']:r for r in case['rows']};development=case['id']==plan['development']['id']
        for ply in range(max(map(int,case['wire']))+1):
            obs=history.accept(case['wire'][str(ply)])
            if ply:
                move=chess.Move.from_uci(case['own'][str(ply-1)]) if (ply%2==1)==side else None
                if move:recent.append(move.uci())
                white,black=_obs_piece_bitmasks(obs)
                event=(move is not None,(move.from_square,move.to_square,move.promotion or 0) if move else (0,0,0),
                       int(obs.visibility_mask),[*white,*black],
                       -1 if obs.own_capture_square is None else int(obs.own_capture_square),
                       -1 if obs.opp_capture_landing_square is None else int(obs.opp_capture_landing_square))
                digest=extend_digest(digest,event)
            if ply not in rows:continue
            row=rows[ply];assert row['endpoint']==ply and row['digest']==digest and row['move']==case['own'][str(ply)]
            if development:
                if ply==plan['development']['ply']:
                    contracts(history,chess.Move.from_uci(row['move']),plan,out)
                continue
            total+=1
            if row['source']!='emergency':continue
            emergencies+=1;legal=history.legal_moves();original=chess.Move.from_uci(row['move'])
            assert original==min(legal,key=lambda m:m.uci())
            allowance=min(plan['policySeconds'],plan['budgetFraction']*row['budgetSeconds'])
            start=time.monotonic();selected,report=choose(history,legal,original,enabled=True,end=start+allowance)
            elapsed=time.monotonic()-start
            assert selected in legal and elapsed<=allowance+plan['elapsedSlackSeconds']
            start=time.monotonic();rich,rich_report=rich_choose(history,legal,recent,end=start+allowance)
            assert rich in legal and rich_report['completed'] and time.monotonic()-start<=allowance+plan['elapsedSlackSeconds']
            assert report['completed']
            results.append(dict(case=case['id'],game=case['gameId'],ply=ply,side=side,privateObservation=history.current,
                                original=original.uci(),firstKnownSafe=report['firstKnownSafe'],exposure=selected.uci(),
                                rich=rich.uci(),report=report,seconds=elapsed))
        save(out/'selection-progress.json',dict(lastCase=case['id'],totalDecisions=total,emergencies=emergencies))
    save(out/'selections.json',results)
    save(out/'selection-seal.json',dict(sha256=sha(out/'selections.json'),totalDecisions=total,emergencies=emergencies,
                                       refereeTruthUsed=False,cases=len(plan['cases'])))


def audit(plan,out):
    import chess
    from referee import FowBoard,fow_moves,position_key,outcome
    seal=json.loads((out/'selection-seal.json').read_text());assert sha(out/'selections.json')==seal['sha256']
    rows=json.loads((out/'selections.json').read_text());audits=[];by_case={c['id']:c for c in plan['cases']}
    for case_id,case in by_case.items():
        targets={r['ply']:r for r in rows if r['case']==case_id}
        if not targets:continue
        replay=json.loads((ROOT/case['replay']).read_text());board=FowBoard();counts=Counter({position_key(board):1})
        for ply,frame in enumerate(replay['frames']):
            if ply:
                move=chess.Move.from_uci(frame['move']);assert move in fow_moves(board)
                board.push(move);counts[position_key(board)]+=1
            if ply not in targets:continue
            row=targets[ply];assert board.turn==row['side'] and frame[case['side']]==row['privateObservation']
            loss={};details={};opponent_win='0-1' if row['side'] else '1-0'
            for arm in ('original','firstKnownSafe','rich','exposure'):
                move=chess.Move.from_uci(row[arm]);assert move in fow_moves(board)
                child=board.copy(stack=False);child.push(move);counter=counts.copy();counter[position_key(child)]+=1
                result=outcome(child,counter);loss[arm]=bool(result and result[0]==opponent_win)
                details[arm]=result
            if row['report']['activated']:
                assert loss['original'],'Claimed certain visible loss was not an actual loss'
            else:
                assert row['exposure']==row['original']
            audits.append(dict(case=case_id,game=row['game'],ply=ply,activated=row['report']['activated'],
                               moves={arm:row[arm] for arm in loss},loss=loss,terminal=details))
    assert len(audits)==len(rows)
    active=[r for r in audits if r['activated']]
    helped=[r for r in active if r['loss']['firstKnownSafe'] and not r['loss']['exposure']]
    harms={arm:[r for r in active if not r['loss'][arm] and r['loss']['exposure']] for arm in ('firstKnownSafe','rich')}
    gate=(len(active)>=plan['minimumActivations'] and len({r['game'] for r in helped})>=plan['minimumImprovedGames']
          and not any(harms.values()))
    assert sha(out/'selections.json')==seal['sha256']
    save(out/'audit.json',dict(integrityPassed=True,usefulnessGatePassed=gate,totalDecisions=seal['totalDecisions'],
        emergencyDecisions=len(rows),activations=len(active),activationGames=len({r['game'] for r in active}),
        incrementalAvoidedLosses=len(helped),incrementalImprovedGames=len({r['game'] for r in helped}),
        introducedLosses={arm:len(items) for arm,items in harms.items()},
        activeLosses={arm:sum(r['loss'][arm] for r in active) for arm in ('original','firstKnownSafe','rich','exposure')},
        allEmergencyLosses={arm:sum(r['loss'][arm] for r in audits) for arm in ('original','firstKnownSafe','rich','exposure')},
        maximumPolicySeconds=max((r['seconds'] for r in rows),default=0.),audits=audits,
        newGames=0,strengthEvidence=False,controllerInstalled=False,defaultChanged=False,
        limitations='One-ply post-decision results on fixed historical paths. No saved games, fresh strength result or Linux integration/timing claim. Unknown-source counts are not calibrated probabilities.'))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--stage',choices=['prepare','select','audit']);args=parser.parse_args()
    plan=json.loads(args.plan.read_text());out=ROOT/plan['output']
    if args.stage:
        {'prepare':prepare,'select':select,'audit':audit}[args.stage](plan,out);return
    with locked_job(args.plan) as job:
        for stage in ('prepare','select','audit'):
            job.run(stage,[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),'--stage',stage],plan[stage+'Seconds'])


if __name__=='__main__':main()
