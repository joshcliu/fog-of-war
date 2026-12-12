"""Fresh equal-clock games of immutable anytime packages and frozen v5."""
import argparse
from collections import Counter
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
if __name__=='__main__':
    os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
from benchmarks.live_belief import matches,study as live
from benchmarks.misty_validation import audit as audit_module
from benchmarks.compiled_reach.growth_protocol_audit import audit_protocol
from benchmarks.misty_goal_roster import match as roster
from benchmarks.misty_validation import contracts
from benchmarks.search_value_checkpoint import study as prior
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.submission_composition.study import read,save,sha,unpack

ARCHIVE='fogitos-anytime-growth-128-rc2.zip'


def build(plan,out):
    assert read(ROOT/plan['qualification'])['passed']
    path=ROOT/plan['candidateArchive']; digest=plan['remoteHashes'][plan['candidateArchive']]
    unpack(path,out/'growth/package',digest)
    shutil.copy(path,out/ARCHIVE)
    return dict(archive=sha(out/ARCHIVE),qualifiedArchive=digest)


def audit(replay,groups,game,specs,clock):
    assert game['failure'] is None and replay.get('failedSide') is None
    assert game['result']==replay['result'] in ('1-0','0-1','1/2-1/2')
    assert game['reason']==replay['reason'] and game['plies']==len(replay['frames'])-1
    expected=.5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==(game['color']=='white'))
    assert game['score']==expected
    roster.replay_truth(replay,clock)
    sides=[game['color'],'black' if game['color']=='white' else 'white']
    with patch.object(audit_module, "audit_protocol", audit_protocol):
        report=roster.audit_game(replay,dict(zip(sides,groups)),dict(zip(sides,specs)),clock)
    for rows,spec in zip(groups,specs):
        assert rows and spec['kind']=='bounded-misty'
        for row in rows:
            assert row['error'] is None and row['catastropheShortcircuit']['enabled']
            info=row.get('anytimeSearch')
            root_cap=128 if info else 32
            node_cap=262144 if info and info['growth'] else 8192
            assert len(set(row['roots']))==len(row['roots'])<=min(root_cap,row['currentWorlds'])
            assert row['treeNodes']<=node_cap and row['currentWorlds']<=262144
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
            if info:
                assert info['quickStandby'] is True
                if info['checkedMove'] is not None:
                    assert info['checkedKind'] in ('king_checked_policy','full_commit')
                assert info['nodeCeiling']==node_cap and info['staged']==info['growth']
                assert info['maxAtomicSeconds']<=.04
                if row['iterations']>0:
                    assert info['checkedMove']==row['move'] and info['checkedIterations']>=1
                    assert info['checkedEndpoint']==row['endpoint'] and info['checkedDigest']==row['digest']
                    assert not row['guardIncomplete'] or info['usedCheckedCheckpoint']
    return report


def activation(rows,arm):
    assert rows and arm in ('growth','fixed','release')
    counts=Counter()
    for row in rows:
        info=row.get('anytimeSearch')
        assert bool(info)==(arm!='release')
        if info:
            assert info['growth']==(arm=='growth')
            counts['checkedDecisions']+=info['checkedMove'] is not None
            counts['retainedCheckedDecisions']+=info['usedCheckedCheckpoint']
            counts['largeTrees']+=row['treeNodes']>8192
        counts['emergencies']+=row['source']=='emergency'
        counts['decisions']+=1
        counts['incompleteLaterChecks']+=bool(row['guardIncomplete'])
    return dict(counts)


def summary(plan,games):
    cells={}
    for g in games:
        if g['stage']!='population':continue
        cell=cells.setdefault(g['opponent'],{})
        key=(g['seed'],g['color']);assert key not in cell
        cell[key]=g['score']
    assert set(cells)=={'frozen','fixed'}
    for cell in cells.values():
        assert len(cell)==24 and len({s for s,c in cell})==12
        assert all((s,'white') in cell and (s,'black') in cell for s,c in cell)
    scores={op:dict(points=sum(cell.values()),wins=sum(v==1 for v in cell.values()),
        draws=sum(v==.5 for v in cell.values()),losses=sum(v==0 for v in cell.values()),
        pairedScore=interval({s:(cell[s,'white']+cell[s,'black'])/2 for s,c in cell})) for op,cell in cells.items()}
    return dict(cells=scores,eligibleForFurtherTesting=all(c['points']>=15 for c in scores.values()),
                promotion=False)


def inherit_safety(plan,index):
    spec=plan['games'][index]
    receipt=read(ROOT/plan['safetyReaudit'])
    assert receipt['passed'] and spec['stage']=='safety'
    old=ROOT/receipt['sourceStudy']/'growth'/spec['id']
    evidence=next(row for row in receipt['games'] if row['id']==spec['id'])
    assert evidence['passed'] and read(old/'game/summary.json')==evidence['game']
    for path,digest in receipt['pins'].items():
        if path.startswith(str(old.relative_to(ROOT))+'/'):
            assert sha(ROOT/path)==digest,path
    out=ROOT/plan['output']/'growth'/spec['id']
    shutil.copytree(old/'game',out/'game')
    # Keep original failure reports and executions; add the corrected audit.
    save(out/'inherited.json',dict(source=str(old.relative_to(ROOT)),
        originalExecution=evidence['originalExecution'],newBotExecution=False,
        reaudit=plan['safetyReaudit']))
    save(out/'game/audit-revalidated.json',dict(passed=True,report=evidence['audit']))
    for name,value in [('activation.json',evidence['activation']),
                       ('opponent-activation.json',evidence['opponentActivation'])]:
        path=out/'game'/name
        if path.exists(): assert read(path)==value
        else: save(path,value)


def game(plan,index):
    if plan['games'][index]['stage']=='safety':
        return inherit_safety(plan,index)
    standard=contracts.command_for
    out=ROOT/plan['output']
    def command(root,spec,manifest,seed,log):
        if spec.get('useAnytimeFixed'):
            return [str(ROOT/plan['python']),'-I','-S','-B',str(out/'fixed/package/launch.py'),
                    '--seed',str(seed),'--metrics',str(log)]
        return standard(root,spec,manifest,seed,log)
    with patch.object(contracts,'command_for',command),patch.object(live,'strict_audit',audit),\
         patch.object(roster,'closed_audit',live.audited_result),patch.object(prior,'activation',activation):
        prior.game(plan,index)
    g=plan['games'][index]
    if g['opponent']=='fixed':
        folder=out/g['arm']/g['id']/'game'
        assert read(folder/'opponent.launch.json')['candidate']==plan['labels']['fixed']
        save(folder/'opponent-activation.json',activation(prior.metrics(folder/'opponent.jsonl'),'fixed'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--game',type=int)
    args=p.parse_args();plan=read(args.plan)
    if args.game is None:
        matches.run(plan,args.plan.resolve(),'growth',ARCHIVE,build,
            lambda rows:dict(**summary(plan,rows),inheritedSafetyGames=8,
                             newlyPlayedGames=48,safetyReaudit=plan['safetyReaudit']))
    else:
        game(plan,args.game)
