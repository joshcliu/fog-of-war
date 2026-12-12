"""Post-hoc referee audit of already finished private-input diagnostic output.

No engine or bot runs here. Full-board truth is used only after the private probe
has produced its choices. Diagnostic proposals are not the original game samples.
"""
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'vendor/mit-starter'))
import chess
from referee import FowBoard, fow_moves, observation


def review(out):
    plan = json.loads((ROOT/'benchmarks/plans/sketch5-compact-forensics-2026-10-28.json').read_text())
    report = dict(strengthEvidence=False, exactProductionSamples=False, positions=[], games=[])
    for index, case in enumerate(plan['cases']):
        frames = json.loads((ROOT/case['replay']).read_text())['frames']
        game = next(g for g in json.loads((ROOT/case['summary']).read_text())['games'] if g['color']==case['color'])
        rows = {r['ply']:r for r in map(json.loads,(out/f'stream-{index:02d}/stdout.txt').read_text().splitlines())}
        side = case['color']=='white';board = FowBoard();all_backups=[]
        for ply, frame in enumerate(frames[:-1]):
            if ply: board.push(chess.Move.from_uci(frame['move']))
            if observation(board,side)!=frame[case['color']]:
                raise ValueError('Stored observation disagrees with referee')
            if board.turn != side: continue
            metrics=game['metrics'][ply//2];played=frames[ply+1]['move']
            if metrics['move']!=played: raise ValueError('Misaligned played move')
            if metrics.get('compactMode')!='abstract-search':continue
            all_backups.append(metrics)
            if ply not in rows:continue
            row=rows[ply];legal=list(fow_moves(board));safe=[]
            for move in legal:
                child=board.copy(stack=False);child.push(move);king=child.king(side)
                if king is not None and not child.is_attacked_by(not side,king):safe.append(move.uci())
            if set(row['actions'])!={m.uci() for m in legal}:raise ValueError('Legal-set mismatch')
            for k in range(6):
                pieces=int(board.pieces(k+1,not side))
                if pieces & ~int(row['possible'][k]) or not row['low'][k]<=pieces.bit_count()<=row['high'][k]:
                    raise ValueError('True piece excluded from domains/count intervals')
            after=board.copy(stack=False);after.push(chess.Move.from_uci(played));king=after.king(side)
            attackers=list(after.attackers(not side,king));scenarios=[]
            for sample in row['boards']:
                b=FowBoard(sample['fen'])
                if observation(b,side)!=frame[case['color']]:raise ValueError('Sample visibility mismatch')
                if {m.uci() for m in fow_moves(b)}!=set(row['actions']):raise ValueError('Sample legal-set mismatch')
                scenarios.append(b)
            threats=[]
            for square in attackers:
                piece=after.piece_at(square)
                threats.append(dict(piece=piece.symbol(),square=chess.square_name(square),
                    visibleBefore=frame[case['color']][square]!='?',
                    inDomain=bool(int(row['possible'][piece.piece_type-1])&(1<<square)),
                    sampledBoardsWithAttacker=sum(b.piece_at(square)==piece for b in scenarios)))
            means=[statistics.mean(len(b.pieces(k,not side)) for b in scenarios) for k in range(1,7)] if scenarios else []
            actual=list(len(board.pieces(k,not side)) for k in range(1,7))
            previous=frames[ply-1][case['color']] if ply else frame[case['color']]
            missing=[chess.square_name(s) for s in range(64) if previous[s].isalpha() and previous[s].isupper()==side and frame[case['color']][s]!=previous[s]]
            selected=dict(row['actions'][played]);selected['move']=played
            candidates=sorted([dict(v,move=m) for m,v in row['actions'].items()],key=lambda a:a.get('score',-9),reverse=True)
            report['positions'].append(dict(seed=case['seed'],color=case['color'],outcome=case['score'],
                ply=ply,played=selected,diagnosticChoice=row.get('diagnosticChoice'),
                topDiagnosticActions=candidates[:5],actualSafeActions=safe,
                actualSafeActionScores=[dict(row['actions'][m],move=m) for m in safe],
                attackers=threats,legalCount=len(legal),visibleEnemy=sum(c.isalpha() and c.isupper()!=side for c in frame[case['color']]),
                ownPiecesMissingSincePreviousObservation=missing,previousOwnMove=frames[ply-1]['move'] if ply else None,
                requiredSquares=[chess.square_name(s) for s in range(64) if int(row['required'])&(1<<s)],
                domainSizes=[int(x).bit_count() for x in row['possible']],promotionsPossible=row['promotionsPossible'],
                enemyActualCounts=actual,enemySampleMeanCounts=means,
                sampleCount=len(scenarios),safeCertificateCount=row['safeCount'],
                originalSafeCertificateCount=metrics['compactSafeActions'],
                originalSeconds=metrics['compactSeconds'],originalRemainingSeconds=metrics['clockAtPrompt'],
                lastBackup=ply==case['plies'][-1],replay=case['replay']))
        report['games'].append(dict(seed=case['seed'],color=case['color'],score=case['score'],
            backupDecisions=len(all_backups),certifiedDecisions=sum(m['compactSafeActions']>0 for m in all_backups),
            backupSeconds=sum(m['compactSeconds'] for m in all_backups),
            medianBackupSeconds=statistics.median(m['compactSeconds'] for m in all_backups)))
    (out/'posthoc-review.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    result=review(ROOT/'results/sketch5-compact-forensics-2026-10-28')
    for row in result['positions']:
        if row['lastBackup']:
            print(json.dumps({k:row[k] for k in ['seed','color','outcome','ply','played','diagnosticChoice','attackers','safeCertificateCount','domainSizes','promotionsPossible','enemyActualCounts','enemySampleMeanCounts']}))
