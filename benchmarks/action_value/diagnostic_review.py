"""Passive independent private-transcript and diagnostic-artifact review."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit import save
from benchmarks.action_value.audit_evidence import read,sha

def review(plan):
    out=ROOT/plan['output'];terminal=read(out/'terminal.json');assert not terminal['failed'] and terminal['provenancePassed']
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')=={**plan['hashes'],**plan['remoteHashes']}
    assert read(out/'protocol.json')==plan;local=0
    for name,digest in before.items():
        p=ROOT/name
        if p.is_file():assert sha(p)==digest,name;local+=1
    name=Path(plan['failedCorpus'])/plan['sourceFolder']/plan['side']/'private-rpc.jsonl';source=ROOT/name
    if not source.is_file():source=ROOT/'results/action-value-failure-snapshot-2026-11-12-v1'/name
    assert sha(source)==before[str(name)]
    original=[json.loads(s) for s in source.read_text().splitlines()]
    actual=[json.loads(s) for s in (out/'actor/private-rpc.jsonl').read_text().splitlines()]
    result=read(out/'result.json');trace=[json.loads(s) for s in (out/'actor/diagnostic-play.jsonl').read_text().splitlines()]
    assert result['failureReproduced'] and result['observedReturncode']==1
    assert len(original)==len(actual) and len(actual)%2==1
    searches=[]
    for i in range(0,len(original)-1,2):
        assert original[i]==actual[i] and actual[i]['direction']=='input'
        assert original[i+1]['direction']==actual[i+1]['direction']=='output'
        q=actual[i]['value'];old=original[i+1]['value'];got=actual[i+1]['value']
        if 'op' not in q:assert got['ready'] and old['ready']
        elif q['op']=='play':
            for field in ('move','fixed','state','uci'):assert old[field]==got[field],(i,field)
            searches.append(got)
        else:assert old==got,(i,q['op'])
    assert original[-1]==actual[-1] and actual[-1]['value']==dict(op='play',iterations=128,seconds=20.)
    assert len(trace)==len(searches)+1==result['matchedPriorSearchDecisions']+1
    for t,s in zip(trace,searches):assert t['kind']=='return' and t['row']==s['row'] and t['move']==s['move']
    final=read(out/'decision-detail.json');assert final==trace[-1] and sha(out/'decision-detail.json')==result['rawDetailSha256']
    row=final['row'];assert row['error'] is None and row['searchInterrupted'] and row['source']=='search'
    assert row['completedPolicyRetained'] and not row['guards'] and row['iterations']==96
    assert row['decisionSeconds']<row['budgetSeconds'] and row['currentWorlds']==14943 and row['enumerationComplete']
    assert all(row['uci'][k]==0 for k in ('restarts','stops','drains','hardKills')) and not row['uci']['pending']
    assert final['move']==row['move']=='c8e6' and row['ply']==31
    if 'interruptions' in final:
        assert final['interruptions']==[dict(message='bounded tree capacity',phase='search')]
        nodes=final['liveTreeSizes'][0];assert nodes<=final['treeLimit'] and nodes+256>final['treeLimit']==8192
    return dict(passed=True,privatePrefixMatchedSearches=len(searches),failureReproduced=True,localPins=local,
        remotePins=len(before),stopReason=final.get('interruptions'),completedIterations=row['iterations'],
        liveTreeSizes=final.get('liveTreeSizes'),treeLimit=final.get('treeLimit'),worlds=row['currentWorlds'],
        decisionSeconds=row['decisionSeconds'],legalRetainedMove=final['move'],trainingAdmission=False,strengthEvidence=False)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();r=review(read(a.plan));save(a.output,r);print(json.dumps(r,indent=2))

if __name__=='__main__':main()
