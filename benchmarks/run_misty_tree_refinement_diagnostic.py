"""Isolated tree-refinement validity study. Never launches games or promotes."""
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
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered', 'Draft cannot execute'
    assert isinstance(plan['resolveThroughout'], bool), 'Parent must be selected before registration'
    completed = json.loads((ROOT / plan['prerequisiteProgress']).read_text())
    assert completed['status'] == 'complete; no promotion'
    assert completed['stages']['screen']['games'] == 24
    assert not completed['stages']['screen']['partial']
    assert completed['stages']['screen']['cleanAudits'] and not completed['stages']['screen']['failures']
    assert not completed['goalAchieved'], 'Goal already achieved; no automatic follow-up'
    audit = json.loads((ROOT / plan['prerequisiteAudit']).read_text())
    assert audit['passed'] and not audit['goalAchieved']
    assert audit['scores']['screen']['games'] == 24
    assert audit['scores']['screen']['points'] == completed['stages']['screen']['points']
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', parity=[], capacity=[], deadlines=[], private=[],
                    strengthEvidence=False, gamesAuthorized=False)

    def checkpoint(**updates):
        progress.update(updates, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']) as slot:
            verify_files(plan)
            parent_path = ROOT / plan['parentManifest']
            assert sha(parent_path) == plan['parentManifestSha256']
            parent = json.loads(parent_path.read_text())
            verify_files(parent)
            expected = [validate(json.loads((ROOT / case).read_text())) for case in plan['cases']]
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            end = time.monotonic() + plan['wallSeconds']

            def execute(cmd, name, cap):
                remaining = end - time.monotonic()
                assert remaining > 0, 'Wall limit exhausted'
                result = run_logged(cmd, out / name, 0,
                    timeout=min(cap, remaining), slot_fd=slot)
                assert result['returncode'] == 0, name + ' failed; no reroll'
                assert result['peakProcessTreeRssBytes'] < 6 * 1024**3
                return result

            checkpoint(status='isolated Python overlay')
            execute([parent['python'], ROOT / 'benchmarks/misty_tree_refinement/build.py',
                     '--parent', parent_path, '--output', ROOT / plan['build']], 'overlay-build', 120)
            manifest_path = ROOT / plan['build'] / 'manifest.json'
            manifest = json.loads(manifest_path.read_text())
            assert not manifest['nativeRebuilt']
            verify_files(manifest)
            save(out / 'installation-manifest.json', manifest)
            save(out / 'provenance.json', dict(protocolSha256=sha(args.plan),
                parentManifestSha256=sha(parent_path), overlayManifestSha256=sha(manifest_path),
                expectedDecisions=expected))

            def common(source):
                flags = ['--stockfish', parent['stockfish'], '--source', source]
                if plan['resolveThroughout']:
                    flags += ['--resolve-throughout']
                return flags

            def fixed(seed, arm, iterations, directory, force=False):
                source = parent['source'] if arm == 'frozen' else manifest['source']
                cmd = [parent['python'], ROOT / 'benchmarks/misty_tree_refinement/fixed_probe.py',
                       *common(source), '--case', ROOT / plan['parityCase'], '--seed', seed,
                       '--iterations', iterations]
                if arm == 'on':
                    cmd += ['--tree-refinement']
                if force:
                    cmd += ['--force-deadline']
                execute(cmd, directory, 90)
                return json.loads((out / directory / 'stdout.txt').read_text().strip().splitlines()[-1])

            for i in range(2):
                seed = plan['paritySeed'] + i
                checkpoint(status='below-cap fixed-work parity', active=seed)
                rows = [fixed(seed, arm, 8, f'parity/{seed}-{arm}')
                        for arm in (['frozen', 'off', 'on'] if i == 0 else ['on', 'off', 'frozen'])]
                assert rows[0]['result'] == rows[1]['result'] == rows[2]['result']
                assert not any(row['interrupted'] or row['trace']['frozen']
                               or row['trace']['capacityExceptions'] for row in rows)
                progress['parity'].append(dict(seed=seed, matched=True))
                checkpoint(active=None)

            for i in range(2):
                seed = plan['capacitySeed'] + i
                checkpoint(status='capacity and continued equilibrium', active=seed)
                rows = {}
                for arm in (['frozen', 'off', 'on'] if i == 0 else ['on', 'off', 'frozen']):
                    rows[arm] = fixed(seed, arm, plan['capacityIterations'], f'capacity/{seed}-{arm}')
                off, on = rows['off'], rows['on']
                assert rows['frozen']['result'] == off['result'], 'Default-off capacity parity failed'
                assert rows['frozen']['trace']['capacityExceptions'] == off['trace']['capacityExceptions']
                assert off['trace']['capacityExceptions'], 'Capacity stop not reproduced'
                assert off['interrupted'] and not off['trace']['frozen']
                assert on['trace']['frozen'] and not on['trace']['capacityExceptions']
                assert not on['interrupted'], 'Fixed-work refinement did not finish cleanly'
                assert on['result']['solution']['iterations'] == plan['capacityIterations']
                assert on['result']['solution']['iterations'] > off['result']['solution']['iterations']
                assert on['result']['solution']['treeNodes'] == on['trace']['frozenNodes'] <= 8192
                # Before freezing, even the complete policy/value snapshots must
                # match. Afterwards only policy refinement may change the result.
                boundary = on['trace']['frozenAfterCheckpoint']
                before = {r['iterations']: r['policyDigest'] for r in off['trace']['snapshots']
                          if r['iterations'] <= boundary}
                after = {r['iterations']: r['policyDigest'] for r in on['trace']['snapshots']
                         if r['iterations'] <= boundary}
                assert before and before == after, 'Changed solver before freeze'
                progress['capacity'].append(dict(seed=seed, matchedPrefix=len(before), defaultOffMatched=True,
                    controlIterations=off['result']['solution']['iterations'],
                    candidateIterations=on['result']['solution']['iterations'],
                    frozenNodes=on['trace']['frozenNodes'], actualCapacityException=True,
                    policyChanged=off['result']['solution']['policy'] != on['result']['solution']['policy'],
                    moveChanged=off['result']['move'] != on['result']['move']))
                checkpoint(active=None)

            for i in range(2):
                seed = plan['deadlineSeed'] + i
                checkpoint(status='completed policy on forced deadline', active=seed)
                row = fixed(seed, 'on', plan['capacityIterations'], f'deadline/{seed}', force=True)
                assert row['trace']['forcedAt'] and row['interrupted']
                assert not row['trace']['capacityExceptions']
                progress['deadlines'].append(dict(seed=seed,
                    retainedIterations=row['result']['solution']['iterations'], passed=True))
                checkpoint(active=None)

            for i, case in enumerate(plan['cases']):
                verify_files(plan)
                verify_files(manifest)
                hardware_gate()
                seed = plan['privateSeed'] + i
                summaries, records = {}, {}
                for arm in (['off', 'on'] if i % 2 == 0 else ['on', 'off']):
                    checkpoint(status='paired private histories', active=f'{i}-{arm}')
                    folder = out / f'private/{i}-{arm}'
                    cmd = [parent['python'], ROOT / 'benchmarks/misty_tree_refinement/probe.py',
                           *common(manifest['source']), '--case', ROOT / case, '--seed', seed,
                           '--output', folder]
                    if arm == 'on':
                        cmd += ['--tree-refinement']
                    execute(cmd, f'private-process/{i}-{arm}', plan['perCaseSeconds'])
                    summaries[arm] = json.loads((folder / 'summary.json').read_text())
                    records[arm] = [json.loads(line) for line in (folder / 'decisions.jsonl').read_text().splitlines()]
                    assert summaries[arm]['decisions'] == expected[i]
                assert summaries['on']['emergencies'] <= summaries['off']['emergencies'], 'Extra emergency decisions'
                assert not summaries['on']['capacityStops'], 'Growth guard still interrupts refinement'
                assert [r['ply'] for r in records['off']] == [r['ply'] for r in records['on']]
                progress['private'].append(dict(case=case, seed=seed, summaries=summaries))
                checkpoint(active=None)
            capacity_count = sum(p['summaries']['off']['capacityStops'] for p in progress['private'])
            refined_count = sum(p['summaries']['on']['refinedDecisions'] for p in progress['private'])
            assert capacity_count > 0 and refined_count > 0, 'No private-history mechanism coverage'
            verify_files(plan)
            verify_files(manifest)
            gate = dict(passed=True, capacityStops=capacity_count, refinedDecisions=refined_count,
                        pairedPrivateDecisions=sum(expected), strengthEvidence=False, gamesAuthorized=False)
            save(out / 'gate.json', gate)
            checkpoint(status='complete; diagnostic passed; separate game protocol required', active=None)
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
