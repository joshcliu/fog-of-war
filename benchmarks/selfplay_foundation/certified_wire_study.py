"""Local full-game protocol qualification, with independent private-input inference.

This qualifies the optional adapter, not arena dependencies or Linux strength.
It never updates weights or changes the base bot's source/defaults.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.selfplay_foundation.certified_policy_pilot import read, sha, save


def verify_inference(replay, side, model, seed):
    import numpy as np
    import torch
    from research.selfplay.private import PrivateStream, pad_actions
    from research.selfplay.private_tactics import certify
    from research.selfplay.model import Policy
    from research.selfplay.episodes import state_digest
    name = 'white' if side else 'black'
    logs = [json.loads(line) for line in replay['privateDiagnostics'][name].splitlines()]
    assert logs[0]['policyStateDigest'] == state_digest(model)
    assert logs[0]['privateTactics'] and logs[0]['seed'] == seed
    records = iter(logs[1:]); stream = PrivateStream(side)
    hidden = model.initial_state(1); rng = np.random.default_rng(seed)
    calls = masked = 0; max_error = 0.
    with torch.no_grad():
        for ply, frame in enumerate(replay['frames'][:-1]):
            # No true board or opponent move is supplied to this replay client.
            event = stream.observe(frame[name])
            hidden, spatial = model.observe(torch.tensor(np.stack([event.features])), hidden)
            if not event.own_turn:
                continue
            row = next(records)
            actions, mask = map(torch.tensor, pad_actions([event]))
            logits, value = model.decision(hidden, spatial, actions, mask)
            base, _ = Policy.decision(model, hidden, spatial[:, :, :32], actions, mask)
            flags = [certify(frame[name], side, m, event.moves).certified_loss for m in event.moves]
            excluded = [m for m, flag in zip(event.moves, flags) if flag and not all(flags)]
            assert row['excludedMoves'] == excluded and row['privateTactics']
            assert row['retainedActions'] == len(event.moves) - len(excluded)
            expected_mask = [m in excluded for m in event.moves]
            assert torch.isneginf(logits[0]).tolist() == expected_mask
            removed = float(base.softmax(-1)[0, torch.tensor(expected_mask)].sum())
            probs = logits.softmax(-1)[0].numpy().astype(np.float64); probs /= probs.sum()
            chosen = int(rng.choice(len(event.moves), p=probs))
            assert event.moves[chosen] == row['move'] == replay['frames'][ply + 1]['move']
            error = max(abs(float(value[0]) - row['value']), abs(float(probs[chosen]) - row['probability']),
                        abs(removed - row['removedBasePolicyMass']))
            assert error <= 1e-6
            max_error = max(max_error, error); masked += bool(excluded); calls += 1
            stream.record_move(row['move'])
    assert next(records, None) is None
    return dict(passed=True, decisions=calls, maskedDecisions=masked,
                maximumPredictionError=max_error, allSampledActionsReproduced=True,
                hiddenStateInputs=False, modelUpdates=0)


def main():
    from benchmarks.compute_slot import compute_slot
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'darwin'
    with compute_slot(plan['id']):
        out = ROOT / plan['output']; out.mkdir(exist_ok=False); save(out / 'protocol.json', plan)
        started = time.monotonic(); progress = dict(status='preflight', games=[], attempts=[])
        def record(status):
            progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out / 'progress.json', progress)
        def verify():
            assert time.monotonic() - started < plan['wallSeconds']
            for p, digest in plan['hashes'].items(): assert sha(ROOT / p) == digest, p
        def expired(*_): raise TimeoutError('Registered full-game wall guard')
        signal.signal(signal.SIGALRM, expired)
        try:
            verify(); record('preflight')
            review = read(ROOT / plan['pilotReview'])
            assert review['passed'] and review['diagnosticSignalPassed']
            freeze = subprocess.check_output([sys.executable, '-m', 'pip', 'freeze'], text=True)
            assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtimeFreezeSha256']
            (out / 'environment.txt').write_text(freeze)
            import torch
            import referee
            from research.selfplay.bot import load
            from research.selfplay.certified_policy import CertifiedPolicy
            from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
            from benchmarks.selfplay_foundation.audit_wire import audit_game
            torch.set_num_threads(1)
            model = CertifiedPolicy.from_base(load(ROOT / plan['model']), True)
            # Exact default-off protocol parity on a previously audited old-bot
            # transcript; no new games or model selection from this fixture.
            fixture = read(ROOT / plan['parityReplay']); side = plan['paritySide']
            inputs = [e['text'] for e in fixture['protocol']['events']
                      if e['direction'] == 'input' and e['side'] == side]
            startup = json.loads(fixture['privateDiagnostics'][side].splitlines()[0])
            outputs = []
            for module in ('research.selfplay.bot', 'research.selfplay.certified_bot'):
                command = [sys.executable, '-m', module, '--model', str(ROOT / plan['model']),
                           '--seed', str(startup['seed'])]
                result = subprocess.run(command, input='\n'.join(inputs) + '\n', capture_output=True,
                                        text=True, timeout=plan['contractSeconds'])
                (out / (module.rsplit('.', 1)[1] + '-parity.log')).write_text(result.stderr)
                assert result.returncode == 0
                outputs.append(result.stdout)
            assert outputs[0] == outputs[1]
            expected = [e['text'] for e in fixture['protocol']['events']
                        if e['direction'] == 'output' and e['side'] == side]
            assert outputs[0].splitlines() == expected
            save(out / 'default-off-parity.json', dict(passed=True, outputLines=len(expected),
                fixtureSha256=sha(ROOT / plan['parityReplay'])))
            for spec in plan['games']:
                verify(); record('playing ' + spec['id'])
                folder = out / spec['id']; folder.mkdir()
                attempt = dict(**spec, status='started'); progress['attempts'].append(attempt)
                record('starting ' + spec['id'])
                candidate = [sys.executable, '-u', '-m', 'research.selfplay.certified_bot',
                    '--model', str(ROOT / plan['model']), '--seed', str(spec['seed'] * 2), '--private-tactics']
                opponent = [sys.executable, '-u', str(ROOT / plan['opponents'][spec['opponent']]),
                            '--seed', str(spec['seed'] * 2 + 1)]
                commands = [candidate, opponent] if spec['white'] else [opponent, candidate]
                save(folder / 'commands.json', commands); isolation = []; begin = time.monotonic()
                signal.alarm(min(plan['gameWallSeconds'], max(1, int(plan['wallSeconds'] - (begin - started)))))
                try:
                    with patch.object(referee, 'Bot', isolated_bot(referee.Bot, isolation)):
                        replay = referee.run_match(*commands, base=spec['base'], increment=spec['increment'],
                            max_plies=1000, match_id=spec['id'], white_name='certified' if spec['white'] else spec['opponent'],
                            black_name=spec['opponent'] if spec['white'] else 'certified')
                finally:
                    signal.alarm(0); save(folder / 'isolation.json', isolation)
                save(folder / 'replay.json', replay)
                row = dict(**spec, result=replay['result'], reason=replay['reason'],
                    failure=replay.get('failedSide'), elapsedSeconds=time.monotonic() - begin)
                progress['games'].append(row); record('auditing ' + spec['id'])
                audit = audit_game(replay, spec['white'], plan['modelSha256'], isolation, memory_gib=4)
                inference = verify_inference(replay, spec['white'], model, spec['seed'] * 2)
                save(folder / 'audit.json', audit); save(folder / 'inference.json', inference)
                assert audit['maxChargedSeconds'] <= plan['limits']['adapterMaxChargeSeconds'], 'Adapter latency gate'
                row.update(score=audit['score'], plies=audit['plies'], decisions=audit['privateDecisions'],
                    maskedDecisions=inference['maskedDecisions'], maxChargedSeconds=audit['maxChargedSeconds'],
                    auditPassed=True)
                attempt['status'] = 'completed'; verify(); record('closed ' + spec['id'])
            assert len(progress['games']) == 8 and all(a['status'] == 'completed' for a in progress['attempts'])
            save(out / 'gate.json', dict(passed=True, games=progress['games'], failures=0,
                points=sum(g['score'] for g in progress['games']), strengthEvidence=False,
                maxChargedSeconds=max(g['maxChargedSeconds'] for g in progress['games']),
                elapsedSeconds=time.monotonic() - started, modelSha256=plan['modelSha256'],
                linuxQualified=False, arenaQualified=False, defaultChanged=False))
            record('completed; local wire safety only')
        except BaseException as error:
            if progress['attempts'] and progress['attempts'][-1]['status'] == 'started':
                progress['attempts'][-1].update(status='failed', error=repr(error))
            progress['error'] = repr(error); record('failed; preserve all attempts')
            save(out / 'gate.json', dict(passed=False, error=repr(error), games=progress['games']))
            raise


if __name__ == '__main__': main()
