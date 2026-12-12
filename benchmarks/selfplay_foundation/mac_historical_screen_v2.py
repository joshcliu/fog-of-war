"""Fresh V2 screen: complete local diagnostic retention; unchanged bots."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.selfplay_foundation.certified_policy_pilot import read, sha, save


def main():
    from benchmarks.compute_slot import compute_slot
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'darwin'
    with compute_slot(plan['id']):
        out = ROOT / plan['output']; out.mkdir(exist_ok=False); save(out / 'protocol.json', plan)
        started = time.monotonic(); progress = dict(status='preflight', games=[], attempts=[])
        os.nice(10)
        os.environ.update(RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                          MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='')
        def verify():
            assert time.monotonic() - started < plan['wallSeconds']
            for p, h in plan['hashes'].items(): assert sha(ROOT / p) == h, p
        def record(status):
            progress.update(status=status, checkedAt=datetime.now(timezone.utc).isoformat())
            save(out / 'progress.json', progress)
        def expired(*_): raise TimeoutError('Registered historical-game wall guard')
        signal.signal(signal.SIGALRM, expired)
        try:
            verify(); record('preflight')
            failed_review = read(ROOT / plan['failedStudyReview'])
            assert failed_review['failedOriginalStudy'] and failed_review['diagnosisVerified']
            assert not failed_review['passed'] and len(failed_review['reports']) == 1
            assert failed_review['points'] == 0
            assert read(ROOT / plan['retentionContracts'])['overflowRejected']
            safety = read(ROOT / plan['wireReview'])
            assert safety['passed'] and safety['failures'] == 0 and len(safety['games']) == 8
            assert read(ROOT / plan['opponentReview'])['all16AuditsPassed']
            opponent_plan = read(ROOT / plan['opponentPlan'])
            for p, h in opponent_plan['hashes'].items(): assert plan['hashes'][p] == h
            freeze = subprocess.check_output([sys.executable, '-m', 'pip', 'freeze'], text=True)
            assert hashlib.sha256(freeze.encode()).hexdigest() == plan['runtimeFreezeSha256']
            (out / 'environment.txt').write_text(freeze)
            import torch
            import referee
            from benchmarks.selfplay_foundation.complete_diagnostics import complete_diagnostics, contracts
            save(out / "diagnostic-retention-contracts.json", contracts(referee))
            from research.selfplay.bot import load
            from research.selfplay.certified_policy import CertifiedPolicy
            from benchmarks.selfplay_foundation.audit_wire import audit_game
            from benchmarks.selfplay_foundation.certified_wire_study import verify_inference
            from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
            from benchmarks.misty_rules_baselines.study import audit as audit_misty
            torch.set_num_threads(1)
            model = CertifiedPolicy.from_base(load(ROOT / plan['model']), True)
            runtime = read(ROOT / opponent_plan['manifest'])
            fixture = ROOT / plan['opponentFixture']
            old_spec = read(fixture / 'summary.json')
            original_audit = audit_misty(opponent_plan, old_spec, read(fixture / 'replay.json'),
                [json.loads(x) for x in (fixture / 'candidate.jsonl').read_text().splitlines()],
                read(fixture / 'turn-isolation.json'))
            assert original_audit == {k:v for k,v in read(fixture / 'audit.json').items() if k != 'summary'}
            save(out / 'opponent-fixture-audit.json', original_audit)
            for spec in plan['games']:
                verify(); folder = out / spec['id']; folder.mkdir()
                progress['attempts'].append(dict(**spec, status='started')); record('playing ' + spec['id'])
                candidate = [sys.executable, '-u', '-m', 'research.selfplay.certified_bot', '--model',
                    str(ROOT / plan['model']), '--seed', str(spec['seed'] * 2), '--private-tactics']
                opponent = [runtime['pythonPath'], str(ROOT / 'benchmarks/misty_rules_baselines/local_wire.py'),
                    '--arm', 'parent', '--cost-plan', str(ROOT / plan['opponentPlan']),
                    '--identity-output', str(folder / 'opponent-identity.json'), '--bounded', '--king-guard',
                    '--deadline-contract', '--seed', str(spec['seed'] * 2 + 1),
                    '--stockfish', runtime['stockfish'], '--metrics', str(folder / 'opponent.jsonl')]
                commands = [candidate, opponent] if spec['white'] else [opponent, candidate]
                save(folder / 'commands.json', commands); isolation = []; begin = time.monotonic()
                signal.alarm(min(plan['gameWallSeconds'], max(1, int(plan['wallSeconds'] - (begin - started)))))
                try:
                    with complete_diagnostics(referee), patch.object(referee, 'Bot', isolated_bot(referee.Bot, isolation)):
                        replay = referee.run_match(*commands, base=180, increment=2, max_plies=1000,
                            match_id=spec['id'], white_name='Frozen neural + private tactics' if spec['white'] else 'Frozen Mac Misty combined EP',
                            black_name='Frozen Mac Misty combined EP' if spec['white'] else 'Frozen neural + private tactics')
                finally:
                    signal.alarm(0); save(folder / 'isolation.json', isolation)
                save(folder / 'replay.json', replay)
                result = replay['result']
                score = None if result == '*' else .5 if result == '1/2-1/2' else float(result == ('1-0' if spec['white'] else '0-1'))
                row = dict(**spec, result=result, reason=replay['reason'], failure=replay.get('failedSide'),
                    score=score, plies=len(replay['frames']) - 1, seconds=time.monotonic() - begin)
                progress['games'].append(row); record('auditing ' + spec['id'])
                candidate_audit = audit_game(replay, spec['white'], plan['modelSha256'], isolation)
                inference = verify_inference(replay, spec['white'], model, spec['seed'] * 2)
                other_spec = dict(color='black' if spec['white'] else 'white', base=180, increment=2, maxPlies=1000)
                metrics = [json.loads(x) for x in (folder / 'opponent.jsonl').read_text().splitlines()]
                opponent_audit = audit_misty(opponent_plan, other_spec, replay, metrics, isolation)
                identity = read(folder / 'opponent-identity.json')
                assert identity['arm'] == 'parent' and not identity['costEnabled'] and identity['privateCastling']
                assert identity['runtimeFlags'] == dict(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1', FOW_INFORMATION_COST='0')
                for p, h in identity['hashes'].items(): assert sha(ROOT / p) == plan['hashes'][p] == h
                save(folder / 'candidate-audit.json', candidate_audit)
                save(folder / 'candidate-inference.json', inference)
                save(folder / 'opponent-audit.json', opponent_audit)
                row.update(auditPassed=True, privateDecisions=candidate_audit['privateDecisions'],
                    maskActivations=inference['maskedDecisions'], opponentSources=opponent_audit['sources'])
                progress['attempts'][-1]['status'] = 'completed'; verify(); record('closed ' + spec['id'])
                print(json.dumps(dict(completedGames=len(progress['games']),
                    points=sum(g['score'] for g in progress['games']), last=row)), flush=True)
            assert len(progress['games']) == 24 and all(a['status'] == 'completed' for a in progress['attempts'])
            points = sum(g['score'] for g in progress['games'])
            paired = [(progress['games'][i]['score'] + progress['games'][i+1]['score']) / 2 for i in range(0,24,2)]
            save(out / 'gate.json', dict(completed=True, clean=True, games=24, points=points,
                pairedPoints=paired, advanced=points >= 15, failures=0,
                evidenceHost='macOS', linuxValidated=False, confirmationLaunched=False,
                defaultChanged=False, arenaUpload=False, elapsedSeconds=time.monotonic()-started))
            record('completed; independent full audit required')
        except BaseException as error:
            if progress['attempts'] and progress['attempts'][-1]['status'] == 'started':
                progress['attempts'][-1].update(status='failed', error=repr(error))
            progress['error'] = repr(error); record('failed; preserve all attempts')
            save(out / 'gate.json', dict(completed=False, clean=False, advanced=False,
                games=len(progress['games']), error=repr(error), defaultChanged=False))
            raise


if __name__ == '__main__': main()
