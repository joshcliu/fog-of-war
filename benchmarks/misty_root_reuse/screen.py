"""Full-length Mac root-reuse screen, gated by the separate safety review."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_lazy_material.local_screen import schedule, summarize, contracts


def read(path): return json.loads(Path(path).read_text())


def match(plan, spec, out):
    from referee import run_match
    from benchmarks.misty_tree_capacity.safety import audit
    from benchmarks.misty_capacity_early.terminal_review import replay_truth
    from benchmarks.misty_root_reuse.wire import lineage
    assert spec['stage']=='screen' and (spec['base'],spec['increment'],spec['maxPlies'])==(180,2,1000)
    runtime = read(ROOT/plan['manifest']); paths = [out/'candidate.jsonl', out/'parent.jsonl']; commands = []
    for i, (arm, metrics) in enumerate(zip(('reuse','parent'), paths)):
        commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_root_reuse/local_wire.py'),
            '--arm', arm, '--bounded', '--king-guard', '--deadline-contract', '--seed', str(spec['seed']+i*1000000),
            '--stockfish', runtime['stockfish'], '--metrics', str(metrics)])
    ordered = commands if spec['color']=='white' else commands[::-1]
    save(out/'commands.json', ordered); start = time.monotonic()
    names = ['Root reuse (Mac screen)', 'Frozen Idle Budget (Mac screen)']
    if spec['color']=='black': names.reverse()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'],
        white_name=names[0], black_name=names[1])
    save(out/'replay.json', replay)
    groups = [[json.loads(s) for s in p.read_text().splitlines()] if p.exists() else [] for p in paths]
    sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
    result = replay['result']
    score = None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary = dict(seed=spec['seed'], color=spec['color'], stage='screen', result=result, score=score,
        reason=replay['reason'], failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start, strengthEvidence=True, linuxValidated=False, evidenceHost='macOS')
    save(out/'summary.json', summary)
    checked = dict(passed=False, errors=[], summary=summary)
    try:
        replay_truth(replay, spec)
        startup = audit(replay, dict(zip(sides,groups)), dict.fromkeys(sides,8192), spec)
        for i, rows in enumerate(groups):
            assert rows
            for row in rows:
                assert row['error'] is None and row['virtualBytes']==0
                assert row['uci']['restarts']==row['uci']['hardKills']==0
                assert 'lazyMaterial' not in row and 'timingProfile' not in row
                assert len(row['roots'])<=32 and row['currentWorlds']<=262144
                if i==0: assert 0<=row['rootReuse']['overheadSeconds']<=.035
                else: assert 'rootReuse' not in row and 'rootReuseProof' not in row
        proven = lineage(replay, groups[0], sides[0])
        checked.update(passed=True, startup=startup, decisions=[len(g) for g in groups],
            emergencies=[sum(r['source']=='emergency' for r in g) for g in groups],
            incompleteGuards=[sum(r['guardIncomplete'] for r in g) for g in groups],
            appliedDecisions=sum(bool(r['rootReuse'].get('applied')) for r in groups[0]),
            independentlyVerifiedCarriedRoots=proven, strengthEvidence=True, evidenceHost='macOS', linuxValidated=False)
    except (AssertionError, KeyError, ValueError, TypeError) as exc:
        checked['errors'].append(repr(exc))
    save(out/'audit.json', checked)
    if not checked['passed']: raise AssertionError('Screen failure preserved: '+repr(checked['errors']))
    return checked


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int); p.add_argument('--output', type=Path); p.add_argument('--contracts', action='store_true')
    a = p.parse_args(); plan = read(a.plan); specs = schedule(plan)
    if a.contracts: save(a.output/'result.json', contracts(plan,a.output)); return
    if a.index is not None: save(a.output/'result.json', match(plan,specs[a.index],a.output)); return
    assert sys.platform=='darwin'
    with locked_job(a.plan) as job:
        safety = read(ROOT/plan['safetyProtocol']); gate = read(ROOT/plan['safetyGate']); review = read(ROOT/plan['safetyReview'])
        assert gate['passed'] and review['passed'] and review['safetyGatePassed']
        assert gate['protocolSha256']==review['protocolSha256']==sha(ROOT/plan['safetyProtocol'])
        assert review['gateSha256']==sha(ROOT/plan['safetyGate'])
        for path,digest in safety['hashes'].items(): assert sha(ROOT/path)==digest,path
        save(job.out/'host.json',dict(platform=platform.platform(),cpuCount=os.cpu_count(),load=os.getloadavg()))
        save(job.out/'candidate-identity.json',dict(protocolSha256=sha(a.plan),sourcePins=plan['hashes'],
            nativeModuleHashes=job.runtime['nativeModuleHashes'],safetyReviewSha256=sha(ROOT/plan['safetyReview']),
            safetyGateSha256=sha(ROOT/plan['safetyGate']),defaultChanged=False,linuxValidated=False))
        folder = job.out/'contracts'
        job.run('contracts',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--contracts','--output',folder],60)
        assert read(folder/'result.json')['passed']
        for i,spec in enumerate(specs):
            label = f"screen-{spec['seed']}-{spec['color']}"; folder = job.out/label
            job.record(activeGame=spec,hostLoadBeforeGame=os.getloadavg())
            try:
                job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--index',i,'--output',folder],spec['wallSeconds'])
            finally:
                total = summarize(job.out,specs,job.state['attempts'][1:])
                save(job.out/'screen-summary.json',total)
                job.record(completedGames=total['completedGames'],points=total['points'],
                    technicalFailures=total['technicalFailures'],activeGame=None)
            assert total['cleanAudits']
            print(json.dumps({k:total[k] for k in ('completedGames','points','wins','draws','losses','partial')}),flush=True)
        assert not total['partial']
        save(job.out/'gate.json',dict(passed=total['passed'],summary=total,protocolSha256=sha(a.plan),
            completedAt=datetime.now(timezone.utc).isoformat(),sourcePins=len(plan['hashes']),
            strengthEvidence=True,evidenceHost='macOS',linuxValidated=False,goalComplete=False,
            next='Independent terminal review, then separately registered Linux preflight/evaluation only if the full parent screen advances. No promotion or automatic confirmation.'))


if __name__=='__main__': main()
