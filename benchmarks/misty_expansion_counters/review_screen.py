"""Independent raw-game reconstruction and corruption controls for the full screen."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_capacity_early.terminal_review import replay_truth
from benchmarks.misty_native_exchange.local_screen import schedule,summarize


def read(p):return json.loads(Path(p).read_text())


def check(values,spec):
    replay,groups,summary,recorded=values
    replay_truth(replay,spec)
    sides=[spec['color'],'black' if spec['color']=='white' else 'white']
    startup=audit(replay,dict(zip(sides,groups)),dict.fromkeys(sides,8192),spec)
    result=replay['result']
    score=.5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    assert summary['result']==result and summary['score']==score
    assert summary['failure'] is None and summary['reason']==replay['reason']
    assert summary['plies']==len(replay['frames'])-1 and summary['strengthEvidence']
    assert not summary['linuxValidated'] and summary['evidenceHost']=='macOS'
    assert all(summary[k]==spec[k] for k in ('seed','color','stage'))
    assert 0<=summary['seconds']<=spec['wallSeconds']
    for i,group in enumerate(groups):
        assert group
        for row in group:
            assert row['error'] is None and row['virtualBytes']==0
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert len(row['roots'])<=32 and row['currentWorlds']<=262144
            assert row['catastropheShortcircuit']['enabled']
            assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
            stats=row['expansionStatistics'];assert stats['enabled']==(i==0)
            if i==1:assert stats['engines']==[]
            for s in stats['engines']:
                assert len(s)==5 and isinstance(s[4],bool)
                assert all(isinstance(n,int) and n>=0 for n in s[:4])
                assert s[1]==s[2] and s[3]>=s[1]
    active=sum(any(s[1]>0 for s in r['expansionStatistics']['engines']) for r in groups[0])
    assert active>0
    rebuilt=dict(passed=True,errors=[],summary=summary,startup=startup,
        decisions=[len(g) for g in groups],expansionActiveDecisions=active,
        emergencies=[sum(r['source']=='emergency' for r in g) for g in groups],
        incompleteOptionalGuards=[sum(r['guardIncomplete'] for r in g) for g in groups],
        ordinaryPrivateHistory=True,rerooted=False,strengthEvidence=True,linuxValidated=False,evidenceHost='macOS')
    assert rebuilt==recorded
    return rebuilt


def corruptions(values,spec):
    rejected=[]
    for kind in ('score','view','move','clock','forfeit','flag','statistics','decision-count','cancelled-guard','tree-cap'):
        replay,groups,summary,recorded=deepcopy(values)
        if kind=='score':summary['score']=.5 if summary['score']!=.5 else 0.
        elif kind=='view':replay['frames'][1]['white']='?'*64
        elif kind=='move':groups[0][0]['move']='a1a8'
        elif kind=='clock':groups[0][0]['budgetSeconds']+=1
        elif kind=='forfeit':summary['failure']='white'
        elif kind=='flag':groups[0][0]['expansionStatistics']['enabled']=False
        elif kind=='statistics':
            row=next(r for r in groups[0] if r['expansionStatistics']['engines'])
            row['expansionStatistics']['engines'][0][2]+=1
        elif kind=='decision-count':recorded['decisions'][0]+=1
        elif kind=='tree-cap':groups[0][0]['treeNodes']=8193
        else:
            guard=next(g for r in groups[0] for g in r['guards'])
            guard.update(completed=False,output='a1a8')
        try:check([replay,groups,summary,recorded],spec)
        except (AssertionError,ValueError,KeyError,TypeError):rejected.append(kind)
        else:raise AssertionError('Corruption accepted: '+kind)
    return rejected



def review(plan):
    target_path=ROOT/plan['targetProtocol'];target=read(target_path);base=ROOT/target['output']
    progress=read(base/'progress.json');state=read(ROOT/'results/local-jobs'/target['id']/'state.json')
    assert state['status']==progress['status']=='completed' and state['returncode']==0
    assert state['planSha256']==sha(target_path) and progress['active'] is None
    assert read(base/'protocol.json')==target
    specs=schedule(target)
    labels=[f"{s['stage']}-{s['seed']}-{s['color']}" for s in specs]
    assert [a['id'] for a in progress['attempts']]==['contracts']+labels
    assert read(base/'contracts/result.json')['passed']
    for i,a in enumerate(progress['attempts']):
        assert a['status']=='completed' and a['returncode']==0 and a['error'] is None
        assert 0<=a['peakRssBytes']<6*1024**3
        assert 0<=a['seconds']<=(60 if i==0 else specs[i-1]['wallSeconds'])+2
    for name,digest in target['hashes'].items():
        assert sha(ROOT/name)==digest,name
        if name.startswith('benchmarks/'):assert sha(base/'source-snapshot'/name)==digest,name
    runtime=read(ROOT/target['manifest'])
    for name,digest in runtime['nativeModuleHashes'].items():assert sha(name)==digest,name
    for prerequisite in target['prerequisites']:assert read(ROOT/prerequisite)['passed']
    gate=read(base/'gate.json');assert gate['protocolSha256']==sha(target_path)
    assert gate['sourcePins']==len(target['hashes']) and not gate['goalComplete'] and not gate['linuxValidated']
    total=summarize(base,specs,progress['attempts'][1:])
    assert total==read(base/'screen-summary.json')==gate['summary']
    assert not total['partial'] and total['cleanAudits'] and total['completedGames']==24
    assert gate['passed']==(total['points']>=15)
    assert read(base/'candidate-identity.json')==dict(protocolSha256=sha(target_path),sourcePins=target['hashes'],
        nativeModuleHashes=runtime['nativeModuleHashes'],frozenSafetyProtocolSha256=sha(ROOT/target['safetyProtocol']),
        defaultChanged=False,linuxValidated=False)
    games=[];controls=[]
    for i,spec in enumerate(specs):
        folder=base/labels[i];paths=[folder/(r+'.jsonl') for r in ('candidate','parent')]
        groups=[[json.loads(line) for line in p.read_text().splitlines()] for p in paths]
        values=[read(folder/'replay.json'),groups,read(folder/'summary.json'),read(folder/'audit.json')]
        checked=check(values,spec);assert checked==read(folder/'result.json')
        commands=[]
        for j,arm in enumerate(('candidate','parent')):
            config=folder/(arm+'-runtime.json')
            assert read(config)==dict(arms=dict(combined=dict(build=target['build']+'/'+arm,combined=True)))
            commands.append([runtime['pythonPath'],str(ROOT/'benchmarks/misty_expansion_counters/local_wire.py'),
                *(['--expansion-statistics'] if j==0 else []),
                '--correctness-plan',str(config),'--correctness-arm','combined',*target['baseFlags'],
                '--seed',str(spec['seed']+1000000*j),'--stockfish',runtime['stockfish'],'--metrics',str(paths[j])])
        assert read(folder/'commands.json')==(commands if spec['color']=='white' else commands[::-1])
        if i<2:controls.append(corruptions(values,spec))
        games.append(dict(spec=spec,result=checked,inputHashes={p.name:sha(p) for p in [*paths,
            folder/'replay.json',folder/'commands.json',folder/'summary.json']}))
    return dict(passed=True,targetGatePassed=gate['passed'],games=games,corruptionControls=controls,
        scores={k:total[k] for k in ['completedGames','points','wins','draws','losses']},
        sourcePins=len(target['hashes']),newGames=0,strengthEvidence=True,
        linuxValidated=False,goalComplete=False,defaultChanged=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    with locked_job(a.plan) as job:
        result=review(job.plan);result['protocolSha256']=sha(a.plan);save(job.out/'gate.json',result)


if __name__=='__main__':main()
