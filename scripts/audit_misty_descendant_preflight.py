"""Read-only terminal audit of the registered descendant-search preflight."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--status', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    args = p.parse_args()
    assert not args.report.exists()
    report = dict(passed=False, strengthEvidence=False, gamesAuthorized=False)
    try:
        plan = read(args.plan)
        status = read(args.status)
        job = next(j for j in status['jobs'] if j['id']==plan['id'])
        assert job['status']=='completed' and job['exitCode']==0 and job['processPresent'] is False
        assert datetime.fromisoformat(status['checkedAt']) >= datetime.fromisoformat(job['completedAt'])
        assert job['cpuAffinity']==plan['resources']['cpuAffinity']
        assert job['addressSpaceLimitGiB']==plan['resources']['addressSpaceLimitGiB']
        out = ROOT/plan['output']
        gate, progress = read(out/'gate.json'), read(out/'progress.json')
        assert read(out/'protocol.json')==plan
        assert gate['passed'] and gate['protocolSha256']==sha(args.plan)
        assert not gate['gamesAuthorized'] and not gate['strengthEvidence']
        assert progress['status']=='complete; independent audit and fresh safety/screen protocol required'
        assert progress['active'] is None and progress['strengthGames']==0
        expected = [('entrypoint-checks',None,None,None)]
        for mode in ('controller','solver'):
            for i,seed in enumerate(plan[mode+'Seeds']):
                arms = ['parent','off'] if mode=='controller' else ['parent','off','on']
                if i%2: arms.reverse()
                expected.extend((f'{mode}-{seed}-{arm}',mode,seed,arm) for arm in arms)
        assert len(expected)==11
        assert [a['label'] for a in progress['attempts']]==[e[0] for e in expected]
        assert all(a['status']=='completed' and a['returncode']==0 for a in progress['attempts'])
        assert {p.name for p in out.iterdir() if p.is_dir()}=={e[0] for e in expected}|{'host-admission'}
        manifest = read(ROOT/plan['manifest'])
        remote_root = str(Path(manifest['python']).parents[4])
        assert Path(manifest['python']).parents[3].name=='.build'
        prefix = [manifest['python'],remote_root+'/benchmarks/misty_thp/launch.py',
                  '--mode','off','--',manifest['python']]
        evidence = [args.plan,args.status,out/'gate.json',out/'progress.json',out/'protocol.json',Path(__file__)]
        rows = {}
        for label,mode,seed,arm in expected:
            folder = out/label
            execution, command = read(folder/'execution.json'), read(folder/'command.json')
            assert execution['returncode']==0 and 'error' not in execution
            assert 0<=execution['peakProcessTreeRssBytes']<6*1024**3
            assert execution['elapsedSeconds'] <= (31 if mode is None else 91)
            assert command['cpuLane']==plan['resources']['cpuAffinity']
            if mode is None:
                suffix = [remote_root+'/benchmarks/misty_descendant_search/checks.py']
                stderr = (folder/'stderr.txt').read_text()
                assert 'Ran 6 tests' in stderr and stderr.rstrip().endswith('OK')
            else:
                suffix = [remote_root+'/benchmarks/misty_descendant_search/probe.py','--mode',mode,
                    '--arm',arm,'--case',remote_root+'/'+plan['case'],'--seed',str(seed),
                    '--stockfish',manifest['stockfish']]
                row = json.loads((folder/'stdout.txt').read_text().strip().splitlines()[-1])
                assert row['passed'] and row['mode']==mode and row['arm']==arm
                fp = row['fingerprint']
                assert len(fp['roots'])==32 and fp['treeNodes']<=8192
                assert fp['iterations']==(8 if mode=='controller' else 128)
                assert fp['policy'] and all(math.isfinite(v) and v>=0 for v in fp['policy'].values())
                assert abs(sum(fp['policy'].values())-1.)<1e-6
                assert row['before']['currentWorlds']>32
                if mode=='controller':
                    decision = row['decision']
                    assert decision['source']=='search' and not decision['error']
                    assert not decision['guardIncomplete'] and not decision['searchInterrupted']
                    assert decision['idleBeliefBudget']['extraSlices']==0
                    assert decision['decisionSeconds']<=decision['budgetSeconds']+.1
                else:
                    assert row['seconds']<60.1
                    observed = fp['observed']
                    if arm=='on': assert observed['maskCalls']==0
                    else: assert observed['maskCalls']>0
                    if arm!='on': assert observed['maxSelectedDepth']<=3
                rows[mode,seed,arm] = row
            assert command['command']==prefix+suffix
            evidence += [folder/'execution.json',folder/'command.json',folder/'stdout.txt',folder/'stderr.txt']
        groups = []
        for mode in ('controller','solver'):
            for seed in plan[mode+'Seeds']:
                parent,off = rows[mode,seed,'parent'],rows[mode,seed,'off']
                assert parent['before']==off['before'] and parent['fingerprint']==off['fingerprint']
                admission = out/'host-admission'/f'{mode}-{seed}.jsonl'
                observations = [json.loads(line) for line in admission.read_text().splitlines()]
                required = plan['hostAdmission']['consecutiveSamples']
                assert len(observations)>=required
                assert all(r['eligible'] and all(r['checks'].values()) for r in observations[-required:])
                assert observations[-1]['consecutive']==required
                evidence.append(admission)
                if mode=='solver':
                    on = rows[mode,seed,'on']
                    assert on['before']==parent['before'] and on['fingerprint']['roots']==parent['fingerprint']['roots']
                    groups.append(dict(seed=seed,parent=parent['fingerprint']['observed'],
                                       candidate=on['fingerprint']['observed']))
        deeper = sum(g['candidate']['maxExpandedDepth']>=4 for g in groups)
        assert deeper>=1 and gate['deeperCases']==deeper
        assert gate['controllerPairs']==2 and gate['solverGroups']==2 and gate['processes']==11
        local,remote = [],[]
        for name,digest in plan['expectedFilesSha256'].items():
            if (ROOT/name).exists():
                assert sha(ROOT/name)==digest,name
                local.append(name)
            else:
                remote.append(name)
        report.update(passed=True,job=job,processes=11,entrypointTests=6,
            controllerPairs=2,solverGroups=groups,deeperCases=deeper,
            checkedLocalPins=local,remoteRuntimePins=remote,
            hashes={str(p.resolve()):sha(p) for p in evidence},
            limitations=['Fixed-work private-input diagnostic, not game-strength evidence.',
                         'Compiled runtime pins were checked remotely; absent Linux binaries were not rehashed locally.',
                         'A separate safety/strength protocol is required; no automatic games or default promotion.'])
    except Exception as error:
        report['error'] = repr(error)
    report['createdAt'] = datetime.now(timezone.utc).isoformat()
    args.report.parent.mkdir(parents=True,exist_ok=True)
    with args.report.open('x') as stream:
        json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps({k:report[k] for k in ('passed','processes','deeperCases','error') if k in report}))
    if not report['passed']: raise SystemExit(1)


if __name__ == '__main__':
    main()
