"""Development-only audit of clock stops and last-complete-policy preservation."""
import argparse
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compiled_reach.deadline_refine import patch
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha


def main(plan_path):
    plan = read(plan_path)
    with compute_slot(plan['id']):
        for name, digest in plan['hashes'].items():
            assert sha(ROOT/name) == digest, name
        output = ROOT/plan['output']
        work = ROOT/plan['work']
        output.mkdir()
        work.mkdir()
        save(output/'protocol.json', plan)
        shutil.copytree(ROOT/plan['parentWork']/'refinement', work/'source')
        if plan.get('completeDecisionFirst'):
            from benchmarks.compiled_reach.standby_refine import patch as install
            install(work/'source')
        else:
            patch(work/'source')
        save(work/'patched_sources.json', {str(p.relative_to(work/'source')):sha(p)
             for p in (work/'source'/'src').rglob('*.py')})
        for name in ('src/fow_bounded.py','src/fow_chess/cfr/gt_cfr.py'):
            assert sha(work/'source'/name) != sha(ROOT/plan['parentWork']/'refinement'/name)
        pairs = []
        try:
            for i, case in enumerate(plan['cases']):
                match = {}
                arms = plan['arms'][i%3:] + plan['arms'][:i%3]
                for arm in arms:
                    dest = output/f'{i:02}-{arm}.json'
                    with dest.with_suffix('.log').open('x') as log:
                        subprocess.run([sys.executable,'-B',Path(__file__).with_name('deadline_probe.py'),
                                        plan_path,arm,ROOT/case,dest], stdout=log,stderr=subprocess.STDOUT,
                                       timeout=180,check=True)
                    match[arm] = read(dest)
                for arm, result in match.items():
                    r = result['turn']
                    assert r['error'] is None and r['source'] in ('search','search_checkpoint','book')
                    assert r['decisionSeconds'] <= r['budgetSeconds']
                    if arm=='deadline' and plan.get('completeDecisionFirst'):
                        kept=result['checkpoint']
                        assert kept['fullyCheckedMove']==r['move'] and kept['fullyCheckedIterations']>=1
                        if r['guardIncomplete']:
                            assert kept['usedCheckedCheckpoint']
                    else:
                        assert not r['guardIncomplete']
                    assert r['uci']['hardKills'] == r['uci']['restarts'] == 0
                    assert r['treeNodes'] <= 8192 and len(r['roots']) <= 128
                    p = match['parent']
                    for key in ('caseSha256','legal','events','digest','nativeSha256'):
                        assert p[key] == result[key], (i,arm,key)
                    for key in ('roots','currentWorlds','endpoint'):
                        assert p['turn'][key] == r[key], (i,arm,key)
                if match['deadline']['checkpoint']['reason'] == 'publication_reserve':
                    d = match['deadline']
                    assert d['checkpoint']['completed'] == d['checkpoint']['checkpointIterations'] == d['turn']['iterations']
                pairs.append(match)
                print(f'case {i}: '+str({a:m['turn']['iterations'] for a,m in match.items()}),flush=True)
            full = [p for p in pairs if len(p['parent']['turn']['roots'])==128]
            off_parity = all(p['parent']['turn'][k] == p['off']['turn'][k]
                             for p in full for k in ('iterations','move','treeNodes'))
            summary = dict(cases=len(pairs),fullWidth=len(full),defaultOffObservedParity=off_parity,
                           stoppedAtReserve=sum(p['deadline']['checkpoint']['reason']=='publication_reserve' for p in pairs),
                           checkedRollback=sum(p['deadline']['checkpoint'].get('usedCheckedCheckpoint',False) for p in pairs),
                           pausedBeliefSteps=sum(p['deadline']['pausedBeliefSteps'] for p in pairs),
                           clean=True,changedMoves=sum(p['parent']['turn']['move']!=p['deadline']['turn']['move'] for p in pairs),
                           arms={a:dict(medianIterations=statistics.median(p[a]['turn']['iterations'] for p in full),
                                        medianSeconds=statistics.median(p[a]['turn']['decisionSeconds'] for p in full),
                                        beyond608=sum(p[a]['turn']['iterations']>608 for p in full)) for a in plan['arms']})
            summary['mechanicsPassed'] = off_parity and summary['arms']['deadline']['beyond608']>0 and summary['stoppedAtReserve']>0
            save(output/'review.json',summary)
            print(summary,flush=True)
        except BaseException as error:
            save(output/'failure.json',dict(error=repr(error)))
            raise
        finally:
            for name, digest in plan['hashes'].items():
                assert sha(ROOT/name) == digest, name


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--plan',type=Path,required=True)
    main(p.parse_args().plan.resolve())
