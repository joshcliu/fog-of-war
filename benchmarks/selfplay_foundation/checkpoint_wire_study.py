"""CPU batch/stream parity and clock safety for the completed continuation checkpoint.

Uses the registered training runtime on CPU. This is not a gVisor or arena
dependency-version qualification and is not a historical-opponent strength test.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import resource
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n')
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = json.loads(args.plan.read_text())
    if plan['status'] != 'registered' or os.uname().nodename != 'sketch5.csail.mit.edu':
        raise ValueError('Registered Sketch5 study required')
    if os.environ.get('CUDA_VISIBLE_DEVICES') != '' or os.environ.get('FOW_GPU_PILOT') == '1':
        raise ValueError('CPU worker and explicitly disabled CUDA required')
    if sorted(os.sched_getaffinity(0)) != plan['resources']['cpuAffinity']:
        raise ValueError('Incorrect CPU allocation')
    for name in ('.source-slot.lock', '.compute-slot.lock'):
        with (ROOT / 'results' / name).open('a+') as lock:
            try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError: pass
            else: raise RuntimeError('Missing parent lock: ' + name)
    if resource.getrlimit(resource.RLIMIT_AS)[0] != plan['resources']['parentAddressSpaceGiB'] * 1024**3:
        raise ValueError('Incorrect address-space limit')
    if os.getloadavg()[0] > plan['resources']['maxAdmissionLoad1']:
        raise RuntimeError('Host pressure admission')
    output = ROOT / plan['output']; output.mkdir(exist_ok=False)
    save(output / 'protocol.json', plan)
    progress = dict(status='initializing', games=[], strengthEvidence=False)
    started = time.monotonic()
    def checkpoint(status):
        progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat())
        save(output / 'progress.json', progress)
    def verify():
        for path, expected in plan['hashes'].items():
            if sha(ROOT / path) != expected: raise ValueError('Input changed: ' + path)
        if time.monotonic() - started > plan['wallSeconds']: raise TimeoutError('Study wall guard')
    try:
        verify()
        review = json.loads((ROOT / plan['diagnosticReview']).read_text())
        if not review['passed'] or review['games'] != 384 or review['selectedModel']:
            raise ValueError('Completed diagnostic not independently reviewed')
        training = json.loads((ROOT / plan['trainingReview']).read_text())
        completed = next(r for r in training['runs'] if r['id'] == 'seed1-current')
        if not training['passed'] or not completed['targetReached']:
            raise ValueError('Incomplete training arm')
        if completed['final']['sha256'] != plan['modelSha256']:
            raise ValueError('Changed completed checkpoint')
        freeze = subprocess.check_output([str(ROOT / '.tools/bin/uv'), 'pip', 'freeze', '--python', sys.executable], text=True)
        if hashlib.sha256(freeze.encode()).hexdigest() != plan['runtime']['freezeSha256']:
            raise ValueError('Runtime drift')
        (output / 'environment.txt').write_text(freeze)
        import torch
        import numpy as np
        import referee
        from research.selfplay.bot import load
        from research.selfplay.environment import Environment
        from research.selfplay.private import pad_actions
        from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot, contracts
        torch.set_num_threads(1)
        if torch.cuda.is_available(): raise ValueError('CUDA unexpectedly available')
        save(output / 'isolation-contracts.json', contracts())
        from benchmarks.selfplay_foundation.audit_wire import audit_game, contracts as audit_contracts
        fixture = ROOT / plan['auditFixture']
        save(output / 'audit-contracts.json', audit_contracts(
            json.loads((fixture / 'replay.json').read_text()), True, plan['fixtureModelSha256'],
            json.loads((fixture / 'isolation.json').read_text())))
        checkpoint('CPU batch/stream transcript parity')
        model = load(ROOT / plan['model'])
        reference = json.loads((ROOT / plan['parityReference']).read_text())
        assert reference['modelDigest'] == plan['modelStateDigest']
        from research.selfplay.episodes import state_digest
        assert state_digest(model) == plan['modelStateDigest']
        parity = []
        with torch.no_grad():
            for game in reference['games'][:plan['parityGames']]:
                env = Environment(); side = game['candidateWhite']; hidden = model.initial_state(1)
                records = iter(game['candidateDecisions']); max_probability = 0.; max_value = 0.; decisions = 0
                for ply, move in enumerate(game['moves']):
                    event = env.events[side]
                    hidden, spatial = model.observe(torch.from_numpy(np.stack([event.features])), hidden)
                    if event.own_turn:
                        record = next(records); actions, mask = pad_actions([event])
                        logits, value = model.decision(hidden, spatial, torch.from_numpy(actions), torch.from_numpy(mask))
                        index = event.moves.index(move)
                        probability = float(logits.softmax(-1)[0, index])
                        assert record['ply'] == ply and record['move'] == move
                        max_probability = max(max_probability, abs(probability - record['probability']))
                        max_value = max(max_value, abs(float(value[0]) - record['value']))
                        decisions += 1
                    env.step(move)
                assert next(records, None) is None and list(env.terminal) == game['terminal']
                row = dict(seed=game['seed'], candidateWhite=side, decisions=decisions,
                           maxProbabilityError=max_probability, maxValueError=max_value)
                parity.append(row); save(output / 'parity.json', parity)
                if max(max_probability, max_value) > plan['maxParityError']:
                    raise ValueError('CPU batch/stream transcript parity failed')
        del model
        for spec in plan['games']:
            verify(); checkpoint(spec['id'])
            folder = output / spec['id']; folder.mkdir()
            candidate = [sys.executable, '-u', '-m', 'research.selfplay.bot', '--model',
                         str(ROOT / plan['model']), '--seed', str(spec['seed'] * 2)]
            opponent = [sys.executable, '-u', str(ROOT / 'vendor/mit-starter/uniform_random.py'),
                        '--seed', str(spec['seed'] * 2 + 1)]
            commands = [candidate, opponent] if spec['white'] else [opponent, candidate]
            save(folder / 'commands.json', commands)
            isolation = []; begin = time.monotonic()
            try:
                with patch.object(referee, 'Bot', isolated_bot(referee.Bot, isolation)):
                    replay = referee.run_match(*commands, base=spec['base'], increment=spec['increment'],
                        max_plies=1000, match_id=spec['id'],
                        white_name='Recurrent pilot' if spec['white'] else 'Uniform legal',
                        black_name='Uniform legal' if spec['white'] else 'Recurrent pilot')
            finally:
                save(folder / 'isolation.json', isolation)
            save(folder / 'replay.json', replay)
            score = None if replay['result'] == '*' else .5 if replay['result'] == '1/2-1/2' else float(
                replay['result'] == ('1-0' if spec['white'] else '0-1'))
            row = dict(**spec, score=score, result=replay['result'], reason=replay['reason'],
                       failure=replay.get('failedSide'), plies=len(replay['frames']) - 1,
                       seconds=time.monotonic() - begin)
            progress['games'].append(row); checkpoint('auditing ' + spec['id'])
            if row['failure'] or score is None or replay['warnings']:
                raise ValueError('Game failure or truncated diagnostics')
            side = 'white' if spec['white'] else 'black'
            metrics = [json.loads(line) for line in replay['privateDiagnostics'][side].splitlines()]
            assert metrics[0]['event'] == 'startup' and metrics[0]['modelSha256'] == plan['modelSha256']
            rows = metrics[1:]; plies = list(range(0 if spec['white'] else 1, row['plies'], 2))
            assert [m['ply'] for m in rows] == plies
            charged = []
            for m, ply in zip(rows, plies):
                assert m['event'] == 'decision' and m['source'] == 'recurrent_policy' and not m['fallback']
                assert m['move'] == replay['frames'][ply + 1]['move']
                assert all(math.isfinite(v) for v in m.values() if isinstance(v, float))
                assert m['decisionSeconds'] >= 0 and m['observationComputeSeconds'] >= 0
                index = 0 if spec['white'] else 1
                before = replay['frames'][ply]['clocks']; after = replay['frames'][ply + 1]['clocks']
                assert abs(m['clockAtPrompt'] - before[index]) <= 2e-6
                cost = before[index] + spec['increment'] - after[index]
                assert cost >= -2e-6 and after[index] >= 0 and before[1-index] == after[1-index]
                charged.append(cost)
            for color in ('white', 'black'):
                freezes = [e for e in isolation if e['side'] == color and e['operation'] == 'freeze']
                assert len(freezes) == 1 + len(range(0 if color == 'white' else 1, row['plies'], 2))
                assert all(e['sampledRssBytes'] < plan['resources']['maxSampledBotRssGiB'] * 1024**3 for e in freezes)
            row.update(auditPassed=True, decisions=len(rows), medianChargedSeconds=statistics.median(charged),
                maxChargedSeconds=max(charged), medianInternalSeconds=statistics.median(
                    m['decisionSeconds'] + m['observationComputeSeconds'] for m in rows),
                sampledPeakBotRssBytes=max(e['sampledRssBytes'] for e in isolation if e['operation'] == 'freeze' and e['side'] == side))
            save(folder / 'passive-audit.json', audit_game(replay, spec['white'], plan['modelSha256'], isolation,
                memory_gib=plan['resources']['maxSampledBotRssGiB']))
            save(folder / 'audit.json', row); checkpoint('closed ' + spec['id'])
        verify()
        save(output / 'gate.json', dict(passed=True, parity=parity, games=progress['games'],
            elapsedSeconds=time.monotonic() - started, failures=0, strengthEvidence=False,
            arenaSandboxQualified=False, runtimeQualification='Training runtime on CPU, not arena dependency versions', parityKind='CPU batched versus CPU streaming', modelSha256=plan['modelSha256']))
        checkpoint('completed CPU parity and clock safety; no strength claim')
    except BaseException as error:
        progress['error'] = repr(error); checkpoint('failed; stop and preserve evidence')
        save(output / 'gate.json', dict(passed=False, error=repr(error), games=progress['games'], strengthEvidence=False))
        raise


if __name__ == '__main__':
    main()
