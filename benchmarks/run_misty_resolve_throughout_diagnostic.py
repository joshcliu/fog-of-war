"""Bounded paired diagnostic; cannot launch strength games or promote a bot."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_supervised.validate import validate


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    a = p.parse_args()
    plan = json.loads(a.plan.read_text())
    assert plan['status'] == 'registered', 'Draft is not executable'
    parent = json.loads((ROOT / plan['parentOutput'] / 'progress.json').read_text())
    screen = parent['stages']['screen']
    assert parent['status'] == 'complete; no promotion'
    assert screen['games'] == 24 and not screen['partial'] and not screen['failures']
    assert not screen['advanced'], 'Do not interrupt or replace a qualified candidate'
    assert sha(ROOT / plan['baselineManifest']) == plan['baselineManifestSha256']
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', parity=[], pairs=[], strengthEvidence=False, gamesAuthorized=False)

    def checkpoint(**kw):
        progress.update(kw, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as fd:
            verify_files(plan)
            manifest = json.loads((ROOT / plan['baselineManifest']).read_text())
            verify_files(manifest)
            expected = [validate(json.loads((ROOT / case).read_text())) for case in plan['cases']]
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'provenance.json', dict(protocolSha256=sha(a.plan),
                 baselineManifestSha256=sha(ROOT / plan['baselineManifest']), expectedDecisions=expected))
            end = time.monotonic() + plan['wallSeconds']

            def execute(cmd, name, cap):
                left = end - time.monotonic()
                assert left > 0, 'Diagnostic wall budget exhausted'
                result = run_logged(cmd, out / name, 0, timeout=min(cap, left), slot_fd=fd)
                assert result['returncode'] == 0, name + ' failed; preserve and stop'
                assert result['peakProcessTreeRssBytes'] < 6 * 1024**3
                return result

            for i in range(2):
                seed = plan['paritySeed'] + i
                arms = ['frozen', 'off', 'on'] if i == 0 else ['on', 'off', 'frozen']
                rows = []
                for arm in arms:
                    checkpoint(status='early fixed-work parity', active=f'{seed}-{arm}')
                    package = 'misty_coalesced_kluss' if arm == 'frozen' else 'misty_resolve_throughout'
                    cmd = [manifest['python'], ROOT / f'benchmarks/{package}/fixed_probe.py',
                           '--stockfish', manifest['stockfish'], '--case', ROOT / plan['parityCase'],
                           '--seed', seed, '--coalesced-kluss']
                    if arm == 'on':
                        cmd += ['--resolve-throughout']
                    folder = f'parity/{seed}-{arm}'
                    execute(cmd, folder, 120)
                    rows.append(json.loads((out / folder / 'stdout.txt').read_text().strip().splitlines()[-1]))
                assert rows[0] == rows[1] == rows[2], 'Opening/default-off policy parity failed'
                progress['parity'].append(dict(seed=seed, matched=True))
                checkpoint(active=None)
            changed = 0
            for i, case in enumerate(plan['cases']):
                verify_files(plan)
                verify_files(manifest)
                hardware_gate()
                seed = plan['privateSeed'] + i
                summaries = {}
                decisions = {}
                for arm in (['off', 'on'] if i % 2 == 0 else ['on', 'off']):
                    checkpoint(status='paired private histories', active=f'{i}-{arm}')
                    folder = out / f'private-{i}-{arm}'
                    cmd = [manifest['python'], ROOT / 'benchmarks/misty_resolve_throughout/probe.py',
                           '--stockfish', manifest['stockfish'], '--case', ROOT / case,
                           '--seed', seed, '--output', folder]
                    if arm == 'on':
                        cmd += ['--resolve-throughout']
                    execute(cmd, f'private-{i}-{arm}-process', plan['perCaseSeconds'])
                    summaries[arm] = json.loads((folder / 'summary.json').read_text())
                    decisions[arm] = [json.loads(line) for line in (folder / 'decisions.jsonl').read_text().splitlines()]
                    assert summaries[arm]['decisions'] == expected[i]
                assert summaries['on']['emergencies'] <= summaries['off']['emergencies'], 'Introduced extra emergencies'
                assert [r['ply'] for r in decisions['off']] == [r['ply'] for r in decisions['on']]
                changes = sum(x['move'] != y['move'] for x, y in zip(decisions['off'], decisions['on']) if x['ply'] >= 14)
                changed += changes
                progress['pairs'].append(dict(case=case, seed=seed, summaries=summaries, changedLateMoves=changes))
                checkpoint(active=None)
            assert changed > 0, 'No observed late decision effect; no game extension'
            verify_files(plan)
            verify_files(manifest)
            save(out / 'gate.json', dict(passed=True, changedLateMoves=changed,
                 pairedPrivateDecisions=sum(expected), strengthEvidence=False, gamesAuthorized=False))
            checkpoint(status='complete; diagnostic passed; separate safety/game protocol required', active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
