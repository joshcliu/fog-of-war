"""Terminal wire audit with an independent physical-coordinate decision path."""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.selfplay_foundation.certified_policy_pilot import read, sha


def main():
    import numpy as np
    import torch
    from research.selfplay.bot import load
    from research.selfplay.private import PrivateStream, pad_actions
    from research.selfplay.private_tactics import certify
    from benchmarks.selfplay_foundation.audit_wire import audit_game, contracts
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); folder = ROOT / plan['output']; gate = read(folder / 'gate.json')
    state = read(ROOT / 'results/local-jobs' / plan['id'] / 'state.json')
    assert state['status'] == 'completed' and state['returncode'] == 0
    assert gate['passed'] and read(folder / 'protocol.json') == plan
    assert sha(folder / 'environment.txt') == plan['runtimeFreezeSha256']
    for p, h in plan['hashes'].items(): assert sha(ROOT / p) == h, p
    torch.set_num_threads(1); model = load(ROOT / plan['model']); results = []

    @torch.no_grad()
    def decisions(game, side, seed):
        color = 'white' if side else 'black'
        rows = [json.loads(x) for x in game['privateDiagnostics'][color].splitlines()]
        assert rows[0]['privateTactics'] and rows[0]['seed'] == seed
        stream = PrivateStream(side); hidden = model.initial_state(1)
        rng = np.random.default_rng(seed); cursor = 1; maximum_error = 0.
        for ply, frame in enumerate(game['frames'][:-1]):
            event = stream.observe(frame[color])
            hidden, spatial = model.observe(torch.tensor(np.stack([event.features])), hidden)
            if not event.own_turn: continue
            row = rows[cursor]; cursor += 1
            actions, mask = map(torch.tensor, pad_actions([event]))
            raw, value = model.decision(hidden, spatial, actions, mask)
            flags = [certify(frame[color], side, m, event.moves).certified_loss for m in event.moves]
            excluded = [m for m, f in zip(event.moves, flags) if f and not all(flags)]
            assert row['excludedMoves'] == excluded and row['privateTactics']
            keep = torch.tensor([[m not in excluded for m in event.moves]])
            logits = raw.masked_fill(~keep, -torch.inf)
            probabilities = logits.softmax(-1)[0].numpy().astype(np.float64)
            probabilities /= probabilities.sum()
            choice = int(rng.choice(len(event.moves), p=probabilities))
            assert event.moves[choice] == row['move'] == game['frames'][ply + 1]['move']
            error = max(abs(float(probabilities[choice]) - row['probability']),
                abs(float(value[0]) - row['value']),
                abs(float(raw.softmax(-1)[~keep].sum()) - row['removedBasePolicyMass']))
            assert error <= 1e-6
            maximum_error = max(maximum_error, error)
            assert row['retainedActions'] == len(event.moves) - len(excluded)
            stream.record_move(row['move'])
        assert cursor == len(rows)
        return dict(decisions=cursor - 1, maxPredictionError=maximum_error)

    for spec, row in zip(plan['games'], gate['games']):
        assert all(row[k] == v for k, v in spec.items())
        path = folder / spec['id']; replay = read(path / 'replay.json'); isolation = read(path / 'isolation.json')
        audit = audit_game(replay, spec['white'], plan['modelSha256'], isolation)
        assert audit == read(path / 'audit.json') and audit['score'] == row['score']
        assert audit['maxChargedSeconds'] <= plan['limits']['adapterMaxChargeSeconds']
        checked = decisions(replay, spec['white'], spec['seed'] * 2)
        assert checked['decisions'] == row['decisions']
        results.append(dict(id=spec['id'], score=audit['score'], maxChargedSeconds=audit['maxChargedSeconds'], **checked))
    assert len(results) == 8
    first = folder / plan['games'][0]['id']; spec = plan['games'][0]
    fixture = read(first / 'replay.json')
    basic = contracts(fixture, spec['white'], plan['modelSha256'], read(first / 'isolation.json'))
    broken = deepcopy(fixture); color = 'white' if spec['white'] else 'black'
    rows = [json.loads(x) for x in broken['privateDiagnostics'][color].splitlines()]
    rows[1]['excludedMoves'].append(rows[1]['move'])
    broken['privateDiagnostics'][color] = '\n'.join(map(json.dumps, rows))
    try: decisions(broken, spec['white'], spec['seed'] * 2)
    except AssertionError: pass
    else: raise AssertionError('Accepted corrupt certificate telemetry')
    assert read(folder / 'default-off-parity.json')['passed']
    for p, h in plan['hashes'].items(): assert sha(ROOT / p) == h, p
    report = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(args.plan),
        reviewerSha256=sha(__file__), sourcePinsVerified=len(plan['hashes']), games=results,
        points=sum(r['score'] for r in results), failures=0, modelUpdates=0, newGames=0,
        originalPolicyPlusPhysicalMaskReproducedEveryChoice=True,
        corruptionsRejected=basic['corruptionsRejected'] + 1,
        maxChargedSeconds=max(r['maxChargedSeconds'] for r in results),
        privateDecisions=sum(r['decisions'] for r in results), linuxQualified=False, arenaQualified=False,
        strengthEvidence=False, evidenceHashes={str(p.relative_to(ROOT)):sha(p) for p in folder.rglob('*') if p.is_file()})
    with args.output.open('x') as f: json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'evidenceHashes'}, indent=2))


if __name__ == '__main__': main()
