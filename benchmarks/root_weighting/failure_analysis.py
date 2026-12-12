"""Descriptive decomposition of one closed qualification; no new predictions."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import chess
import referee
from benchmarks.compute_slot import compute_slot


def read(path):
    return json.loads(Path(path).read_text())


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def paired_means(rows, names, field):
    games = defaultdict(list)
    for row in rows:
        if row['values'][names[0]][field] is not None:
            games[(row['group'], row['id'])].append(row)
    pairs = defaultdict(list)
    for (group, identity), selected in games.items():
        pairs[group].append({name: np.mean([r['values'][name][field] for r in selected]) for name in names})
    values = {name: float(np.mean([np.mean([g[name] for g in gs]) for gs in pairs.values()]))
              for name in names} if pairs else {}
    return dict(contexts=sum(len(g) for g in games.values()), games=len(games), pairs=len(pairs), means=values)


def run(plan):
    audit = read(ROOT / plan['closedAudit'])
    assert audit['integrityPassed'] and not audit['qualificationGatePassed']
    directory = ROOT / plan['evaluation']; source = read(directory / 'protocol.json')
    names = ['uniform', 'structure', *plan['modelNames']]
    games = read(directory / 'games.json'); original = read(directory / 'review.json')
    rows = []
    with np.load(directory / 'predictions.npz', allow_pickle=False) as arrays:
        for game in games:
            for row in game['decisions']:
                if not row.get('eligible'): continue
                key = row['rawKey']; tokens = arrays[key+'-tokens']; target = arrays[key+'-target']; hidden = arrays[key+'-hidden']
                values = {}
                for name in names:
                    alpha = arrays[key+'-'+name+'-weights']
                    marginal = np.stack([np.bincount(tokens[:,q], weights=alpha, minlength=7) for q in range(64)])
                    error = np.square(marginal - np.eye(7)[target]).sum(1)
                    groups = {'all': hidden, 'occupied': hidden & (target > 0), 'empty': hidden & (target == 0)}
                    values[name] = {field: float(error[mask].mean()) if mask.any() else None for field,mask in groups.items()}
                    assert abs(values[name]['all']-row['scores'][name]['hiddenBrier']) < 1e-12
                    assert abs(values[name]['occupied']-row['scores'][name]['occupiedBrier']) < 1e-12
                rows.append(dict(id=game['id'], group=game['group'], opponent=game['opponent'], side=game['side'],
                    score=game['score'], ply=row['ply'], present=row['actualPlacementPresent'],
                    rawKey=key, roots=row['roots'], values=values))
        splits = {'all': rows}
        for opponent in sorted({r['opponent'] for r in rows}):
            splits['opponent:'+opponent] = [r for r in rows if r['opponent'] == opponent]
        for present in (False, True):
            splits['actualPlacementPresent:'+str(present)] = [r for r in rows if r['present'] == present]
        for lower,upper in plan['plyBands']:
            splits[f'plies:{lower}-{upper}'] = [r for r in rows if lower <= r['ply'] <= upper]
        summary = {label: {field: paired_means(selected,names,field) for field in ('all','occupied','empty')}
                   for label,selected in splits.items()}
        for name in names:
            assert abs(summary['all']['all']['means'][name] - original['metrics']['hiddenBrier']['values'][name]['mean']) < 1e-12
        # Fixed post-hoc extremal cases, explicitly not representative.
        selected = []
        for name in plan['modelNames']:
            ordered = sorted(rows, key=lambda r:(r['values']['structure']['all']-r['values'][name]['all'],r['id'],r['ply']))
            selected += [(name,'harm',ordered[0]),(name,'gain',ordered[-1])]
        disagreement = sorted(rows, key=lambda r:(abs(r['values'][plan['modelNames'][0]]['all']-r['values'][plan['modelNames'][1]]['all']),r['id'],r['ply']))
        selected.append((plan['modelNames'][0],'seed_disagreement',disagreement[-1]))
        folders = {read(ROOT/f/'summary.json')['id']:ROOT/f for f in source['gameFolders']}
        cases = []
        for name,label,row in selected:
            folder = folders[row['id']]; replay = read(folder/'replay.json'); board = referee.FowBoard()
            for frame in replay['frames'][1:row['ply']+1]: board.push_uci(frame['move'])
            actor = row['side']=='white'; frame=replay['frames'][row['ply']]
            assert referee.observation(board,actor)==frame[row['side']]
            log = next(json.loads(s) for s in (folder/'candidate.jsonl').read_text().splitlines() if json.loads(s)['ply']==row['ply'])
            key=row['rawKey'];tokens=arrays[key+'-tokens'];target=arrays[key+'-target'];hidden=arrays[key+'-hidden']
            marginals={n:np.stack([np.bincount(tokens[:,q],weights=arrays[key+'-'+n+'-weights'],minlength=7) for q in range(64)]) for n in names}
            errors={n:np.square(m-np.eye(7)[target]).sum(1) for n,m in marginals.items()}
            squares=sorted(np.flatnonzero(hidden),key=lambda q:(abs(errors['structure'][q]-errors[name][q]),int(q)),reverse=True)[:6]
            details=[]
            for q in squares:
                physical=int(q) if actor else int(q)^56
                details.append(dict(square=chess.square_name(physical),trueEnemyToken=int(target[q]),
                    probabilities={n:dict(empty=float(m[q,0]),actual=float(m[q,target[q]]),mostLikely=int(m[q].argmax())) for n,m in marginals.items()}))
            move=chess.Move.from_uci(log['move']);assert move in referee.fow_moves(board)
            after=board.copy();after.push(move);king=after.king(actor)
            captures=[m.uci() for m in referee.fow_moves(after) if m.to_square==king] if king is not None else []
            cases.append(dict(selection=label,model=name,**row,recordedMove=log['move'],source=log['source'],
                currentWorlds=log['currentWorlds'],coverage=log['snapshot']['coverage'],
                playerVisibleObservation=frame[row['side']],largestProbabilityChanges=details,
                immediateKingCaptureRepliesPosthoc=captures,decisionNotReplayed=True))
    return dict(passed=True,posthocDescriptive=True,groups=summary,cases=cases,
        gateChanged=False,modelSelected=False,newPredictions=False,newMoves=False,
        interpretation='Subgroup means are explanatory, non-additive and unadjusted; extrema are not representative and cannot establish causal move improvement.')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True);args=parser.parse_args()
    plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Closed failure analysis wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result=run(plan)
            for path,digest in plan['hashes'].items():assert sha(ROOT/path)==digest,path
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)
            (out/'review.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
            print(json.dumps({k:v for k,v in result.items() if k not in ('groups','cases')},indent=2))
    except BaseException as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error)),indent=2)+'\n');raise
    finally:signal.alarm(0)


if __name__=='__main__':main()
