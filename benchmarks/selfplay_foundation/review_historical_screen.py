"""Independent private-input review of mixed neural/Misty clocked games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.selfplay_foundation.certified_policy_pilot import read, sha, save


def reproduce(game, side, seed, model, *, incomplete_tail=False):
    """Use the original Policy, physical certificates and original private stream.

    Incomplete-tail mode is a post-failure reconstruction only, never a passed
    provenance/clock audit or substitute for lost original startup telemetry.
    """
    import numpy as np
    import torch
    from research.selfplay.private import PrivateStream, pad_actions
    from research.selfplay.private_tactics import certify
    color = 'white' if side else 'black'
    text = game['privateDiagnostics'][color]
    lines = text.splitlines()
    if incomplete_tail: lines = lines[1:]
    rows = [json.loads(line) for line in lines]
    if not incomplete_tail:
        assert rows[0]['event'] == 'startup' and rows[0]['privateTactics'] and rows[0]['seed'] == seed
        rows = rows[1:]
    by_ply = {r['ply']: r for r in rows}; assert len(by_ply) == len(rows)
    stream = PrivateStream(side); hidden = model.initial_state(1)
    rng = np.random.default_rng(seed); decisions = []; maximum_error = 0.
    with torch.no_grad():
        for ply, frame in enumerate(game['frames'][:-1]):
            event = stream.observe(frame[color])
            hidden, spatial = model.observe(torch.tensor(np.stack([event.features])), hidden)
            if not event.own_turn: continue
            actions, mask = map(torch.tensor, pad_actions([event]))
            raw, value = model.decision(hidden, spatial, actions, mask)
            certificates = [certify(frame[color], side, m, event.moves) for m in event.moves]
            flags = [c.certified_loss for c in certificates]
            excluded = [m for m, f in zip(event.moves, flags) if f and not all(flags)]
            keep = torch.tensor([[m not in excluded for m in event.moves]])
            probabilities = raw.masked_fill(~keep, -torch.inf).softmax(-1)[0].numpy().astype(np.float64)
            probabilities /= probabilities.sum()
            choice = int(rng.choice(len(event.moves), p=probabilities))
            move = event.moves[choice]
            assert move == game['frames'][ply + 1]['move'], (ply, move)
            record = dict(ply=ply, move=move, probability=float(probabilities[choice]),
                value=float(value[0]), excludedMoves=excluded, retainedActions=len(event.moves)-len(excluded),
                removedBasePolicyMass=float(raw.softmax(-1)[~keep].sum()))
            if ply in by_ply:
                row = by_ply.pop(ply)
                for key in ('move', 'excludedMoves', 'retainedActions'): assert record[key] == row[key]
                assert row['privateTactics']
                error = max(abs(record[k] - row[k]) for k in ('probability', 'value', 'removedBasePolicyMass'))
                assert error <= 1e-6; maximum_error = max(maximum_error, error)
            else: assert incomplete_tail
            stream.record_move(move); decisions.append(record)
    assert not by_ply
    return dict(passed=True, originalPolicyPhysicalMaskReplay=True, decisions=decisions,
        maxPredictionError=maximum_error, missingOriginalTelemetry=incomplete_tail,
        fullOriginalTelemetryAudit=not incomplete_tail, newGames=0, modelUpdates=0)


def main():
    import torch
    from research.selfplay.bot import load
    from benchmarks.selfplay_foundation.audit_wire import audit_game, contracts
    from benchmarks.misty_rules_baselines.study import audit as audit_misty
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--failed-tail', action='store_true'); args = parser.parse_args()
    assert not args.output.exists()
    plan = read(args.plan); folder = ROOT / plan['output']; state = read(ROOT / 'results/local-jobs' / plan['id'] / 'state.json')
    gate = read(folder / 'gate.json'); progress = read(folder / 'progress.json')
    assert state['status'] == ('failed' if args.failed_tail else 'completed')
    assert state['returncode'] == (1 if args.failed_tail else 0)
    assert read(folder / 'protocol.json') == plan and sha(folder / 'environment.txt') == plan['runtimeFreezeSha256']
    for p, h in plan['hashes'].items(): assert sha(ROOT / p) == h, p
    torch.set_num_threads(1); model = load(ROOT / plan['model']); reports = []
    for row, spec in zip(progress['games'], plan['games']):
        assert all(row[k] == v for k, v in spec.items())
        game_folder = folder / spec['id']; game = read(game_folder / 'replay.json')
        events = read(game_folder / 'isolation.json')
        expected_score = .5 if game['result'] == '1/2-1/2' else float(game['result'] == ('1-0' if spec['white'] else '0-1'))
        assert row['score'] == expected_score
        physical = reproduce(game, spec['white'], spec['seed'] * 2, model, incomplete_tail=args.failed_tail)
        opponent_spec = dict(color='black' if spec['white'] else 'white', base=180, increment=2, maxPlies=1000)
        metrics = [json.loads(x) for x in (game_folder / 'opponent.jsonl').read_text().splitlines()]
        opponent_audit = audit_misty(read(ROOT / plan['opponentPlan']), opponent_spec, game, metrics, events)
        identity = read(game_folder / 'opponent-identity.json')
        assert identity['arm'] == 'parent' and not identity['costEnabled'] and identity['privateCastling']
        for p, h in identity['hashes'].items(): assert sha(ROOT / p) == h == plan['hashes'][p]
        if not args.failed_tail:
            audit = audit_game(game, spec['white'], plan['modelSha256'], events)
            assert audit == read(game_folder / 'candidate-audit.json')
            assert opponent_audit == read(game_folder / 'opponent-audit.json')
        reports.append(dict(id=spec['id'], score=expected_score, opponentAudit=opponent_audit, privateReplay=physical))
    if args.failed_tail:
        assert len(reports) == 1 and not gate['completed'] and not gate['clean']
    else:
        assert gate['completed'] and gate['clean'] and len(reports) == len(plan['games']) == 24
        assert gate['points'] == sum(r['score'] for r in reports)
        assert gate['advanced'] == (gate['points'] >= 15)
        assert all(a['status'] == 'completed' for a in progress['attempts'])
        spec = plan['games'][0]; game_folder = folder / spec['id']
        contracts(read(game_folder / 'replay.json'), spec['white'], plan['modelSha256'], read(game_folder / 'isolation.json'))
    report = dict(passed=not args.failed_tail, diagnosisVerified=True, failedOriginalStudy=args.failed_tail,
        checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(args.plan), reviewerSha256=sha(__file__),
        sourcePinsVerified=len(plan['hashes']), newGames=0, reports=reports,
        points=sum(r['score'] for r in reports), modelUpdates=0, defaultChanged=False,
        evidenceHashes={str(p.relative_to(ROOT)):sha(p) for p in folder.rglob('*') if p.is_file()})
    with args.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('reports','evidenceHashes')}, indent=2))


if __name__ == '__main__': main()
