"""Closed safety-cohort provenance and replay audit; never executes bots."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_root_reuse.wire import lineage


def read(path): return json.loads(Path(path).read_text())


def check_game(spec, replay, groups, summary, recorded):
    sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
    replay_truth(replay, spec)
    audit(replay, dict(zip(sides, groups)), dict.fromkeys(sides, 8192), spec)
    assert (summary['seed'], summary['color'], summary['stage']) == (spec['seed'], spec['color'], spec['stage'])
    assert summary['result'] == replay['result'] and summary['reason'] == replay['reason']
    assert summary['plies'] == len(replay['frames'])-1 and not summary['failure']
    score = .5 if replay['result']=='1/2-1/2' else float(replay['result']==('1-0' if spec['color']=='white' else '0-1'))
    assert summary['score'] == score and summary['strengthEvidence'] is False
    assert recorded['passed'] and not recorded['errors'] and recorded['summary'] == summary
    previous = None; after_interruption = 0; novel_turns = 0; novel_roots = 0
    for i, rows in enumerate(groups):
        assert rows
        for row in rows:
            assert row['error'] is None and row['virtualBytes'] == 0
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
            assert 'timingProfile' not in row and 'lazyMaterial' not in row
            if i == 1:
                assert 'rootReuse' not in row and 'rootReuseProof' not in row
                continue
            reuse = row['rootReuse']
            assert 0 <= reuse['overheadSeconds'] <= .035
            for capture in reuse['captures']:
                assert 32 <= capture['iterations'] and capture['iterations'] & (capture['iterations']-1) == 0
                assert 0 <= capture['paths'] <= 1024
            if reuse.get('applied'):
                proof = row['rootReuseProof']
                assert proof['iterations'] >= 32 and proof['iterations'] & (proof['iterations']-1) == 0
                assert len(proof['paths']) <= 1024
                assert all(math.isfinite(p['mass']) and p['mass'] > 0 for p in proof['paths'])
                assert previous is not None and previous['move'] == proof['action']
                after_interruption += bool(previous['searchInterrupted'])
                novel = set(row['roots'])-set(reuse['freshRoots'])
                novel_turns += bool(novel)
                novel_roots += len(novel)
            previous = row
    proven = lineage(replay, groups[0], sides[0])
    applied = sum(bool(r['rootReuse'].get('applied')) for r in groups[0])
    interrupted = [r for r in groups[0] if r['searchInterrupted']]
    derived = dict(decisions=[len(g) for g in groups],
        emergencies=[sum(r['source']=='emergency' for r in g) for g in groups],
        candidate32RootDecisions=sum(len(r['roots'])==32 for r in groups[0]),
        appliedDecisions=applied, independentlyVerifiedCarriedRoots=proven,
        interruptedDecisions=len(interrupted),
        completedCapturesOnInterruptedTurns=sum(bool(r['rootReuse']['captures']) for r in interrupted),
        maxOverheadSeconds=max(r['rootReuse']['overheadSeconds'] for r in groups[0]))
    assert all(recorded[k] == v for k, v in derived.items())
    return dict(derived, applicationsFollowingInterruptedSearch=after_interruption,
        decisionsWithRootsMissingFromFreshSample=novel_turns, rootsMissingFromFreshSample=novel_roots,
        seed=spec['seed'], color=spec['color'], stage=spec['stage'], diagnosticScore=score,
        plies=summary['plies'])


def load(base, spec):
    folder = base/f"{spec['stage']}-{spec['seed']}-{spec['color']}"
    replay = read(folder/'replay.json')
    groups = [[json.loads(s) for s in (folder/(role+'.jsonl')).read_text().splitlines()] for role in ('candidate', 'parent')]
    recorded = read(folder/'audit.json'); assert read(folder/'result.json') == recorded
    return replay, groups, read(folder/'summary.json'), recorded


def review(plan, out):
    target = read(ROOT/plan['targetProtocol']); base = ROOT/target['output']; state = read(base/'progress.json')
    assert state['status'] == 'completed' and state['active'] is None
    assert read(base/'protocol.json') == target
    assert [a['id'] for a in state['attempts']] == [f"{s['stage']}-{s['seed']}-{s['color']}" for s in target['games']]
    assert all(a['returncode']==0 and a['status']=='completed' and a['error'] is None and a['peakRssBytes']<6*1024**3 for a in state['attempts'])
    for name, digest in target['hashes'].items():
        assert sha(ROOT/name) == digest, name
        if name.startswith('benchmarks/'): assert sha(base/'source-snapshot'/name) == digest, name
    runtime = read(ROOT/target['manifest'])
    for name, digest in runtime['nativeModuleHashes'].items(): assert sha(name) == digest
    results = []; first = None; first_spec = None
    for spec in target['games']:
        data = load(base, spec); result = check_game(spec, *data); results.append(result)
        folder = base/f"{spec['stage']}-{spec['seed']}-{spec['color']}"
        commands = []
        for i, arm in enumerate(('reuse', 'parent')):
            commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_root_reuse/local_wire.py'),
                '--arm', arm, '--bounded', '--king-guard', '--deadline-contract', '--seed', str(spec['seed']+1000000*i),
                '--stockfish', runtime['stockfish'], '--metrics', str(folder/('candidate.jsonl' if i==0 else 'parent.jsonl'))])
        assert read(folder/'commands.json') == (commands if spec['color']=='white' else commands[::-1])
        if first is None and result['appliedDecisions']:
            first, first_spec = data, spec
    assert first is not None
    rejected = []
    for kind in ('score','clock','view','outcome','forfeit','proof-prefix','proof-action','proof-mass','fresh-component','root-count','mixed-feature'):
        data = deepcopy(first); replay, groups, summary, recorded = data
        row = next(r for r in groups[0] if r['rootReuse'].get('applied'))
        if kind == 'score': summary['score'] = (summary['score']+.5)%1.5
        elif kind == 'clock': row['budgetSeconds'] += 1
        elif kind == 'view': replay['frames'][1]['black'] = '?'*64
        elif kind == 'outcome': replay['reason'] = 'fabricated result'
        elif kind == 'forfeit': replay['failedSide'] = 'white'
        elif kind == 'proof-prefix': row['rootReuseProof']['prefix'][0][1] = '?'*64
        elif kind == 'proof-action': row['rootReuseProof']['action'] = 'a1a8'
        elif kind == 'proof-mass': row['rootReuseProof']['paths'][0]['mass'] = -1.
        elif kind == 'fresh-component': row['rootReuse']['freshRoots'][:16] = row['rootReuse']['freshRoots'][:16][::-1]
        elif kind == 'root-count': row['roots'].append(row['roots'][0])
        elif kind == 'mixed-feature': row['timingProfile'] = {}
        try: check_game(first_spec, *data)
        except (AssertionError, KeyError, ValueError, TypeError): rejected.append(kind)
        else: raise AssertionError('Accepted corrupt evidence: '+kind)
    normal = [r for r in results if r['stage']=='normal']
    checks = dict(allEight=len(results)==8,
        enoughNormal32RootDecisions=sum(r['candidate32RootDecisions'] for r in normal)>=40,
        enoughNormalApplications=sum(r['appliedDecisions'] for r in normal)>=10,
        applicationInTwoNormalGames=sum(r['appliedDecisions']>0 for r in normal)>=2,
        completedCapturesUnderInterruption=sum(r['completedCapturesOnInterruptedTurns'] for r in normal)>0)
    gate = read(base/'gate.json')
    assert gate['checks'] == checks and gate['passed'] == all(checks.values())
    assert gate['protocolSha256'] == sha(ROOT/plan['targetProtocol'])
    save(out/'audit.json', dict(passed=True, safetyGatePassed=gate['passed'], checks=checks,
        games=results, sourcePins=len(target['hashes']), rejectedCorruptions=rejected,
        gateSha256=sha(base/'gate.json'), protocolSha256=sha(ROOT/plan['targetProtocol']),
        strengthEvidence=False, linuxValidated=False, newGames=0,
        limitations='Replay truth used only to audit legal recorded games. Root ancestry audited only from private histories. Capped scores are not strength results.'))


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True); p.add_argument('--check', action='store_true')
    a = p.parse_args(); plan = read(a.plan)
    if a.check: review(plan, ROOT/plan['output']); return
    with locked_job(a.plan) as job:
        job.run('audit', [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(), '--check'], plan['wallSeconds']-10)


if __name__=='__main__': main()
