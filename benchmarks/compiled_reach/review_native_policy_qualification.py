"""Independent closed qualification audit; no new bot execution."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.submission_composition.study import read, save, sha


def review(path):
    plan=read(path);out=ROOT/plan['output'];result=read(out/'review.json')
    assert result['passed'] and read(out/'protocol.json')==plan
    pins={str(path.relative_to(ROOT)):sha(path)}
    for name,digest in {**plan['hashes'],**plan['remoteHashes']}.items():
        if (ROOT/name).is_file():
            assert sha(ROOT/name)==digest,name
            pins[name]=digest
    decisions=[]
    for i,case_path in enumerate(plan['cases']):
        case=read(ROOT/case_path);group={}
        for mode in ('parent','off','on','timed'):
            p=out/f'case-{i:02d}-{mode}.json';value=read(p);pins[str(p.relative_to(ROOT))]=sha(p)
            assert value['case']==case_path and value['mode']==mode and value['passed']
            row=value['turn'];group[mode]=row
            audit_decision(row,case['observations'][-1],case['side'])
            assert row['ply']==row['endpoint']==case['ply']
            assert row['move'] in value['legal'] and row['decisionSeconds']<=row['budgetSeconds']+.05
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert row['kingGuard']['completed'] and value['saved']['move']==row['move']
            if mode in ('on','timed'):
                assert row['nativePolicyCommit']['enabled'] and not row['guards']
                assert value['saved']['kind']=='king_checked_policy'
            if mode=='off':assert not row['nativePolicyCommit']['enabled']
            decisions.append(dict(case=i,mode=mode,move=row['move'],seconds=row['decisionSeconds'],
                                  iterations=row['iterations'],nodes=row['treeNodes']))
        a,b=group['parent'],group['off']
        for key in ('move','source','iterations','treeNodes','roots','currentWorlds','commits'):
            assert a[key]==b[key],(i,key)
        for key in ('completed','counts','values','input','output'):
            assert a['kingGuard'][key]==b['kingGuard'][key],(i,key)
        assert [{k:g[k] for k in ('name','completed','input','output')} for g in a['guards']]==[
            {k:g[k] for k in ('name','completed','input','output')} for g in b['guards']]
        # At matched work, the enabled change must also leave the search itself intact.
        for key in ('iterations','treeNodes','roots','currentWorlds'):
            assert a[key]==group['on'][key],('search changed',i,key)
        assert a['kingGuard']['values']==group['on']['kingGuard']['values']
    for i,mode in enumerate(('expansion','hard','late_commit')):
        p=out/f'case-{90+i:02d}-{mode}.json';value=read(p);pins[str(p.relative_to(ROOT))]=sha(p)
        assert value['passed'];row=deepcopy(value['turn'])
        if mode!='expansion':
            assert row['error']=='whole-turn commit deadline' and value['saved']['retained']
            assert row['commits'][-1][1]==row['move']
            row['error']=None
        assert row['move']==value['saved']['move'] and row['guards']==[]
        audit_decision(row,read(ROOT/plan['faultCase'])['observations'][-1],read(ROOT/plan['faultCase'])['side'])
    receipt=result['package'];archive=ROOT/receipt['archive']
    assert sha(archive)==receipt['sha256']
    with ZipFile(ROOT/plan['parentArchive']) as old,ZipFile(archive) as new:
        manifest=json.loads(new.read('package-manifest.json'))
        assert manifest['candidate']==receipt['label'] and manifest['nativePolicyCommit']
        for name,item in manifest['files'].items():
            data=new.read(name)
            assert len(data)==item['bytes'] and hashlib.sha256(data).hexdigest()==item['sha256'],name
        assert old.namelist()==new.namelist()
        assert sorted(n for n in old.namelist() if old.read(n)!=new.read(n))==receipt['changedFiles']
        for name in old.namelist():
            if name.endswith('.so') or name.endswith('/stockfish'):assert old.read(name)==new.read(name)
    for mode in ('candidate','parent'):
        rows=[json.loads(s) for s in (out/(mode+'-wire.jsonl')).read_text().splitlines()]
        assert len(rows)==1 and rows[0]['error'] is None and rows[0]['kingGuard']['completed']
        if mode=='candidate':assert rows[0]['nativePolicyCommit']['enabled'] and not rows[0]['guards']
    return dict(passed=True,decisions=decisions,faults=3,package=receipt,
                fixedWorkSearchUnchanged=True,defaultOffParity=True,pins=pins,strengthEvidence=False)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True,type=Path);p.add_argument('--output',required=True,type=Path)
    args=p.parse_args()
    with compute_slot('closed native policy qualification audit'):
        result=review(args.plan.resolve());save(args.output,result)
        print(json.dumps(dict(passed=True,decisions=len(result['decisions']),faults=3,package=result['package'])))
