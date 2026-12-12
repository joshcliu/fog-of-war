"""Post-decision terminal audit of the completed sampler screen; no bot calls."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'vendor/mit-starter'), str(ROOT)]
from referee import FowBoard, make_frame, observation
import chess


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    plan_path = ROOT / 'benchmarks/plans/local-misty-threat-strata-screen-2026-11-11-v1.json'
    plan = read(plan_path); base = ROOT / plan['output']; assert read(base / 'progress.json')['status'] == 'completed'
    audit_path = ROOT / 'results/misty-threat-strata-screen-independent-review-2026-11-11-v1.json'
    assert read(audit_path)['passed']
    records = []; inputs = {str(plan_path.relative_to(ROOT)): digest(plan_path),
                           str(audit_path.relative_to(ROOT)): digest(audit_path)}
    chosen = {'screen-83810007-white', 'screen-83810007-black', 'screen-83810011-black'}
    examples = []
    for spec in plan['games']:
        label = f"screen-{spec['seed']}-{spec['color']}"; folder = base / label
        for name in ['summary.json', 'replay.json', 'candidate.jsonl', 'parent.jsonl']:
            inputs[str((folder / name).relative_to(ROOT))] = digest(folder / name)
        replay = read(folder / 'replay.json'); summary = read(folder / 'summary.json')
        rows = [json.loads(s) for s in (folder / 'candidate.jsonl').read_text().splitlines()]
        last = rows[-1]; side = spec['color'] == 'white'; guard = last.get('kingGuard') or {}
        count = guard.get('counts', {}).get(last['move']); values = guard.get('values', {})
        zero = {m: values[m] for m, counts in guard.get('counts', {}).items()
                if m in values and counts == [guard.get('worlds'), 0]}
        best = max(values.values(), default=None)
        record = dict(id=label, points=summary['score'], plies=summary['plies'],
            finalPly=last['ply'], finalMove=last['move'], finalSource=last['source'],
            finalWorlds=last['currentWorlds'], truncated=last['truncated'],
            enumerationComplete=last['enumerationComplete'], guardComplete=guard.get('completed', False),
            sampledKingRisk=count, zeroRiskAlternatives=zero,
            bestSearchValue=best, bestZeroRiskValue=max(zero.values(), default=None),
            zeroRiskWithinValueBand=bool(zero and best-max(zero.values()) <= .2),
            emergencies=sum(r['source'] == 'emergency' for r in rows))
        records.append(record)
        if label not in chosen:
            continue
        board = FowBoard(); states = []
        for frame in replay['frames']:
            if frame['ply']:
                board.push(chess.Move.from_uci(frame['move']))
            assert make_frame(board, [0, 0])['board'] == frame['board']
            states.append(board.copy(stack=False))
        private_examples = []
        for row in rows[-4:]:
            b = states[row['ply']]; view = replay['frames'][row['ply']][spec['color']]
            assert observation(b, side) == view
            move = chess.Move.from_uci(row['move']); after = b.copy(stack=False); after.push(move)
            king = after.king(side)
            roots = [FowBoard(fen) for fen in row['roots']]
            g = row.get('kingGuard') or {}
            private_examples.append(dict(ply=row['ply'], move=row['move'], source=row['source'],
                privateObservation=view, currentWorlds=row['currentWorlds'], truncated=row['truncated'],
                enumerationComplete=row['enumerationComplete'], guard=g, commits=row['commits'],
                sampler=row['threatStrata'], rootCount=len(roots),
                truthAuditOnly=dict(trueFen=b.fen(en_passant='fen'),
                    truePlacementInRoots=any(r.board_fen() == b.board_fen() for r in roots),
                    ownKingAttackedAfter=king is None or after.is_attacked_by(not side, king))))
        examples.append(dict(id=label, decisionSelection='last four candidate decisions; post-selected descriptive examples',
            rows=private_examples, endingMoves=[dict(ply=f['ply'],move=f.get('move')) for f in replay['frames'][-12:]]))
    losses = [r for r in records if r['points'] == 0]
    return dict(sourceSha256=digest(Path(__file__)), games=len(records), points=sum(r['points'] for r in records),
        losses=len(losses), lossFinalSources=dict(Counter(r['finalSource'] for r in losses)),
        lossesWithCompleteRisk=sum(r['guardComplete'] for r in losses),
        lossesWithPositiveKnownRisk=sum(bool(r['sampledKingRisk'] and r['sampledKingRisk'][1]) for r in losses),
        lossesWithZeroRiskAlternative=sum(bool(r['zeroRiskAlternatives']) for r in losses),
        lossesWithZeroRiskInsideBand=sum(r['zeroRiskWithinValueBand'] for r in losses),
        records=records, examples=examples, inputHashes=inputs, engineCalls=0,
        informationUse='Telemetry is private. Full replay states are opened only afterward for descriptive truth audit.',
        causalEvidence=False, strengthEffectOfAlternativeUnknown=True,
        limitation='Terminal choices are outcome-selected diagnostics. A different move could still lose later; sampled zero risk is not guaranteed safety.')


if __name__ == '__main__':
    report = run(); output = ROOT / 'results/misty-threat-strata-screen-game-notes-2026-11-11-v1.json'
    with output.open('x') as stream:
        json.dump(report, stream, indent=2); stream.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('records', 'examples', 'inputHashes')}))
