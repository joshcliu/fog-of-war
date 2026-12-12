"""State-preserving live objective census with offline root-only value bounds."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate,run_logged,save,sha


def read(path):return json.loads(Path(path).read_text())


def contracts(out):
    from unittest.mock import patch
    from benchmarks.misty_live_objective.bounds import contracts as arithmetic
    from benchmarks.misty_live_objective_cached.checks import contracts as cached_contracts
    from benchmarks.misty_live_objective_cached import adapter
    from benchmarks.misty_catastrophe_shortcircuit import combined_adapter,policy
    parent=policy.Controller
    with patch.object(sys,'argv',[adapter.__file__,'--seed','23']),patch.object(combined_adapter,'main') as main:
        adapter.main();assert sys.argv==[combined_adapter.__file__,'--seed','23']
        assert policy.Controller is parent;main.assert_called_once_with()
    save(out/'result.json',dict(passed=True,arithmetic=arithmetic(),cache=cached_contracts(),defaultOffDelegates=True))


def game(plan,index,out):
    from referee import run_match
    from benchmarks.misty_validation.contracts import command_for
    from benchmarks.misty_goal_roster.opponents import command_root
    from benchmarks.misty_goal_roster.match import closed_audit
    spec=plan['games'][index];roster=read(ROOT/plan['parentProtocol']);manifest=read(ROOT/plan['manifest'])
    candidate=dict(roster['bots']['candidate']);candidate.update(adapter='benchmarks/misty_live_objective_cached/adapter.py',
        flags=['--live-objective','--objective-turns',','.join(map(str,plan['captureTurns'])),*candidate['flags']])
    opponent=roster['bots'][spec['opponent']]
    paths=[out/'candidate.jsonl',out/'opponent.jsonl']
    commands=[command_for(ROOT,candidate,manifest,spec['seed'],paths[0]),
        command_for(command_root(roster,spec['opponent'],opponent),opponent,manifest,spec['seed']+1000000,paths[1])]
    ordered=commands if spec['color']=='white' else commands[::-1]
    save(out/'commands.json',ordered);start=time.monotonic()
    names=['Frozen combined parent with objective telemetry',opponent['label']]
    if spec['color']=='black':names.reverse()
    replay=run_match(*ordered,base=plan['clock']['base'],increment=plan['clock']['increment'],
        max_plies=plan['clock']['maxPlies'],white_name=names[0],black_name=names[1]);save(out/'replay.json',replay)
    result=replay['result'];score=None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary=dict(**spec,score=score,result=result,reason=replay['reason'],failure=replay.get('failedSide'),
        plies=len(replay['frames'])-1,seconds=time.monotonic()-start,strengthEvidence=False);save(out/'summary.json',summary)
    rows=[[json.loads(l) for l in p.read_text().splitlines()] if p.exists() else [] for p in paths]
    audited=closed_audit(replay,rows,summary,[candidate,opponent],plan['clock']);captures=[]
    for turn,row in enumerate(rows[0],1):
        if turn not in plan['captureTurns']:
            assert 'liveObjective' not in row;continue
        meta=row['liveObjective'];path=Path(meta['path'])
        assert path.resolve().is_relative_to((out/'candidate.objective').resolve())
        obj=read(path);assert obj['decision']=={k:v for k,v in row.items() if k!='liveObjective'}
        assert obj['chosen']==replay['frames'][row['ply']+1]['move']
        assert obj['observation']==replay['frames'][row['ply']][spec['color']]
        assert obj['privateInputsOnly'] and obj['ownTurn']==turn and not obj['decisionChanged']
        if row['source']=='search':
            s=obj['last'];assert s['iterations']==row['iterations'] and s['treeNodes']==row['treeNodes']
            assert len(s['ourActionValues'])==len(row['roots'])
            assert s['stateUnchanged'] and not s['refereeTruthIncluded']
            assert obj['blueprint']['kind']=='CarryoverBlueprint' and obj['blueprint']['c1Enabled']
        captures.append(dict(turn=turn,ply=row['ply'],path=str(path.relative_to(ROOT)),sha256=sha(path),
            searched=row['source']=='search',readoutSeconds=obj['readoutSeconds'],writeSeconds=meta['writeSeconds']))
    assert len(captures)==sum(t<=len(rows[0]) for t in plan['captureTurns'])
    save(out/'audit.json',dict(passed=True,privateClockAudit=audited,captures=captures,newGames=1,strengthEvidence=False))


def analyze(plan,out):
    from benchmarks.misty_live_objective.bounds import analyze as bounds
    findings=[];unavailable=[]
    for i,spec in enumerate(plan['games']):
        folder=ROOT/plan['output']/f'game-{i}';audit=read(folder/'audit.json');assert audit['passed']
        for item in audit['captures']:
            path=ROOT/item['path'];assert sha(path)==item['sha256'];obj=read(path)
            if not item['searched']:
                unavailable.append(dict(game=i,turn=item['turn'],source=obj['source']));continue
            result=bounds(obj['last'])
            result['firstCheckpoint']=bounds(obj['first'])
            result.update(game=i,opponent=spec['opponent'],color=spec['color'],turn=item['turn'],ply=item['ply'],
                chosen=obj['chosen'],blueprint=obj['blueprint'],iterations=obj['last']['iterations'],
                treeNodes=obj['last']['treeNodes'],readoutSeconds=obj['readoutSeconds'],snapshotSha256=item['sha256'])
            findings.append(result);save(out/'partial.json',dict(findings=findings,unavailable=unavailable))
    classified=Counter(r['classification'] for r in findings)
    save(out/'result.json',dict(passed=True,findings=findings,unavailable=unavailable,classifications=dict(classified),
        previousValuePresent=sum(r['blueprint']['previousValue'] is not None for r in findings),
        resolveWitnessImprovedOver005=sum(r['resolveWitnessImprovement']>.05 for r in findings),
        strengthEvidence=False,automaticGameLaunch=False,limitations=plan['limitations']))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage',choices=('contracts','probe','game','analyze'));p.add_argument('--index',type=int)
    p.add_argument('--arm',choices=('parent','observer'));p.add_argument('--output',type=Path)
    a=p.parse_args();plan=read(a.plan)
    if a.stage:
        if a.stage=='contracts':contracts(a.output)
        elif a.stage=='probe':
            from benchmarks.misty_live_objective_cached.probe import run
            run(plan,a.arm,a.index,a.output)
        elif a.stage=='game':game(plan,a.index,a.output)
        else:analyze(plan,a.output)
        return
    assert plan['status']=='registered'
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(parents=True,exist_ok=False);save(out/'protocol.json',plan)
        state=dict(attempts=[],games=[]);end=time.monotonic()+plan['wallSeconds']
        def record(**kw):state.update(kw,checkedAt=datetime.now(timezone.utc).isoformat());save(out/'progress.json',state)
        def verify():
            for n,h in plan['hashes'].items():assert sha(ROOT/n)==h,n
            for n in (plan['manifest'],plan['candidateManifest']):
                m=read(ROOT/n)
                for name,h in m.get('hashes',m.get('expectedFilesSha256',{})).items():assert sha(ROOT/name)==h,name
            from benchmarks.misty_goal_roster.opponents import verify as opponents
            parent=read(ROOT/plan['parentProtocol']);opponents(parent,read(ROOT/parent['roster'])['localProvenanceAudit']['filesSha256'])
            for n,h in parent['frozenOpponentFiles'].items():assert sha(ROOT/n)==h,n
        try:
            verify();save(out/'hardware.json',hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/') and name.endswith('.py'):
                    dest=out/'source-snapshot'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            python=read(ROOT/plan['manifest'])['python']
            def run(label,stage,seconds,*args):
                verify();record(status='waiting for host readiness',pending=label,active=None);admission.wait(label)
                remaining=end-time.monotonic();assert remaining>0,'Total wall budget expired'
                cmd=[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,__file__,
                    '--plan',a.plan.resolve(),'--stage',stage,'--output',out/label,*args]
                attempt=dict(label=label,status='running');state['attempts'].append(attempt);record(status='running',active=label,pending=None)
                try:
                    execution=run_logged(cmd,out/label,0,timeout=min(seconds,remaining),slot_fd=fd)
                    attempt.update(**execution,status='completed' if execution['returncode']==0 else 'failed')
                except BaseException as e:attempt.update(status='failed',error=repr(e));raise
                finally:
                    if (out/label/'summary.json').exists():state['games'].append(read(out/label/'summary.json'))
                    record(active=None)
                verify();assert execution['returncode']==0 and execution['peakProcessTreeRssBytes']<6*1024**3
            run('contracts','contracts',180)
            assert read(out/'contracts/result.json')['passed']
            for i in range(2):
                for arm in (['parent','observer'] if i==0 else ['observer','parent']):
                    run(f'probe-{i}-{arm}','probe',120,'--index',str(i),'--arm',arm)
                x,y=[read(out/f'probe-{i}-{arm}/result.json') for arm in ('parent','observer')]
                assert x['before']==y['before'] and x['fingerprint']==y['fingerprint'],'Observer changed fixed work'
            performance=[read(out/f'probe-{i}-observer/result.json')['trace']['benchmark'] for i in range(2)]
            total_cached=sum(sum(r['seconds']['cached']) for r in performance)
            total_reference=sum(sum(r['seconds']['reference']) for r in performance)
            assert total_cached/total_reference<=.8,'Less than20percent readout cost reduction'
            assert all(r['ratio']<=1.1 for r in performance),'Readout regressed by over10percent in a case'
            save(out/'preflight.json',dict(passed=True,parityPairs=2,defaultOff=True,
                cachedReadoutSeconds=total_cached,referenceReadoutSeconds=total_reference,
                cachedRatio=total_cached/total_reference,comparisons=performance))
            for i in range(len(plan['games'])):run(f'game-{i}','game',plan['gameWallSeconds'],'--index',str(i))
            run('analysis','analyze',plan['analysisWallSeconds'])
            result=read(out/'analysis/result.json')
            save(out/'gate.json',dict(passed=True,diagnosticOnly=True,capturedSearches=len(result['findings']),
                classifications=result['classifications'],completedGames=len(state['games']),strengthEvidence=False,
                automaticGameLaunch=False,defaultChanged=False))
            record(status='completed; diagnostic only')
        except BaseException as e:record(status='failed; preserve evidence',error=repr(e));raise


if __name__=='__main__':main()
