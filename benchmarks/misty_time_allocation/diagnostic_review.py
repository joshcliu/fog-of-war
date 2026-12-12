"""Independently inspect closed Linux timing diagnostics without rerunning bots."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_time_allocation.audit import expected_budget
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.misty_idle_budget.match import audit_idle
from benchmarks.misty_early_guard.cohort_review import admission


def read(path): return json.loads(Path(path).read_text())


def review(spec):
    cohort = read(ROOT/spec['cohortProtocol'])
    root = ROOT/cohort['output']
    assert read(root/'protocol.json') == cohort
    identity = read(root/'frozen-candidates.json')
    assert identity['protocolSha256'] == sha(ROOT/spec['cohortProtocol'])
    assert identity['manifestSha256'] == sha(ROOT/cohort['manifest'])
    assert identity['parentIdentitySha256'] == sha(ROOT/cohort['frozenParent'])
    assert identity['bots'] == cohort['bots'] and not identity['defaultChanged']
    assert identity['candidateFiles'] == cohort['expectedFilesSha256']
    for name, digest in identity['candidateFiles'].items(): assert sha(ROOT/name) == digest, name
    manifest = read(ROOT/cohort['manifest']); remote_root = Path(manifest['source']).parents[2]
    gate = read(root/'diagnostic-gate.json')
    assert gate['passed'] and gate['processes'] == 21 and not gate['strengthEvidence']
    progress = read(ROOT/spec['diagnosticProgressSnapshot'])
    attempts = progress['diagnosticAttempts']
    assert [a['id'] for a in attempts] == [t['id'] for t in cohort['diagnostics']]
    assert len(attempts) == 21
    admission(root/'host-admission/diagnostics.jsonl', cohort, 256)
    results, rows = {}, {}
    for trial, entry in zip(cohort['diagnostics'], attempts):
        folder = root/'diagnostics'/trial['id']
        execution = read(folder/'execution.json'); command = read(folder/'command.json')
        assert entry['status']=='completed' and entry['returncode']==execution['returncode']==0
        assert entry['peakProcessTreeRssBytes']==execution['peakProcessTreeRssBytes']<6*1024**3
        assert execution['elapsedSeconds'] <= 65
        assert command['cpuLane'] == cohort['resources']['cpuAffinity']
        assert command['command'] == [manifest['python'],str(remote_root/'benchmarks/misty_thp/launch.py'),
            '--mode','off','--',manifest['python'],str(remote_root/'benchmarks/misty_time_allocation/probe.py'),
            '--plan',str(remote_root/spec['cohortProtocol']),*trial['args'],
            '--output',str(remote_root/folder.relative_to(ROOT))]
        result=read(folder/'result.json'); assert result['passed']
        results[trial['id']]=result
        if trial['id']=='contracts':
            assert result['arithmeticCases']==210 and result['restorationOnSuccessAndException']
            assert result['defaultOffDelegation'] and result['registeredGames']==96
            continue
        row=read(folder/'decision.json'); rows[trial['id']]=row
        assert row['snapshot']==result['before']['snapshot']
        for key, field in [('move','move'),('roots','roots'),('iterations','iterations'),('treeNodes','treeNodes'),
                           ('endpoint','endpoint'),('digest','digest')]:
            assert row[key]==result['fingerprint'][field]
        assert row['kingGuard']['counts']==result['fingerprint']['riskCounts']
        assert row['kingGuard']['values']==result['fingerprint']['riskValues']
        arm=result['arm']; profile=None if arm in ('parent','off') else arm
        assert row['budgetSeconds']==expected_budget(row['inputClockSeconds'],2.,profile)
        assert row['decisionSeconds']<=row['budgetSeconds']+.1
        assert 0<row['virtualBytes']<6*1024**3 and row['treeNodes']<=8192 and len(row['roots'])<=32
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        assert row['source'] in ('search','search_checkpoint')
        audit_decision(row,result['before']['observation'],'black')  # Non-book audit does not use color.
        audit_idle(row)
        if profile is not None:
            assert row['timingProfile']['name']==profile
            assert row['timingProfile']['targetBudgetSeconds']==row['budgetSeconds']
        else: assert 'timingProfile' not in row
    for seed in cohort['paritySeeds']:
        assert results[f'parity-{seed}-parent']['fingerprint']==results[f'parity-{seed}-off']['fingerprint']
    groups=[]
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from referee import FowBoard, fow_moves, observation
    for index,case in enumerate(cohort['cases']):
        feature=read(ROOT/case['feature']); history=PrivateHistory(feature['color']=='white')
        for text in feature['observations']: history.accept(text)
        legal=sorted(m.uci() for m in history.legal_moves())
        for fen in feature['roots']:
            board=FowBoard(fen)
            assert observation(board,history.side)==history.current
            assert sorted(m.uci() for m in fow_moves(board))==legal
        arms={name:results[f'case-{index}-{name}'] for name in ('parent',*cohort['arms'])}
        assert all(r['before']==arms['parent']['before'] and r['fingerprint']['roots']==arms['parent']['fingerprint']['roots'] for r in arms.values())
        assert arms['parent']['before']['observation']==feature['observations'][-1]
        for name in arms:
            row=rows[f'case-{index}-{name}']
            assert row['inputClockSeconds']==case['clock'] and row['move'] in legal
            assert row['currentWorlds']==len(feature['roots']) and row['endpoint']==0
        groups.append(dict(case=case['id'],color=feature['color'],clock=case['clock'],
            retainedWorlds=len(feature['roots']),allMovesEqual=len({r['fingerprint']['move'] for r in arms.values()})==1,
            allWorkEqual=len({(r['fingerprint']['treeNodes'],r['fingerprint']['iterations']) for r in arms.values()})==1,
            arms={n:dict(move=r['fingerprint']['move'],nodes=r['fingerprint']['treeNodes'],iterations=r['fingerprint']['iterations'],
                seconds=r['seconds'],budgetSeconds=r['budgetSeconds']) for n,r in arms.items()}))
    return dict(passed=True,processes=21,sourcePins=len(identity['candidateFiles']),defaultOffPairs=2,
                groups=groups,linuxStrengthGames=0,newGames=0,truthUsedForDecisions=False,strengthEvidence=False,
                limitations='Closed diagnostic audit only. Re-rooted retained-private-world fixtures, not full historical beliefs. '
                    'Clock allowances are the intervention; wall-clock throughput varies. No parent or profile strength selection.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--check',action='store_true')
    a=p.parse_args();plan=read(a.plan)
    if a.check:
        result=review(plan);save(ROOT/plan['output']/'audit.json',result)
        print(json.dumps(dict(passed=True,processes=21)));return
    with locked_job(a.plan) as job:
        job.run('review',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--check'],120)


if __name__=='__main__':main()
