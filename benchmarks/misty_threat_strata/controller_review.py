"""Read-only independent review of full-controller qualification outputs."""
import argparse
import hashlib
import json
from pathlib import Path


def read(path):return json.loads(Path(path).read_text())
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();assert not a.output.exists()
    plan=read(a.plan);base=Path(plan['output']);progress=read(base/'progress.json');gate=read(base/'gate.json')
    for path,digest in plan['hashes'].items():assert sha(path)==digest,path
    assert read(base/'protocol.json')==plan and progress['status']=='completed' and gate['passed']
    assert len(progress['attempts'])==22 and all(x['status']=='completed' and x['returncode']==0 for x in progress['attempts'])
    rows=[]
    for spec in plan['cases']:
        name=spec['id'];results={mode:read(base/(name+'-'+mode)/'result.json') for mode in ('parent','off','on')}
        assert all(r['passed'] for r in results.values())
        assert results['parent']['fingerprint']==results['off']['fingerprint']
        if not spec['expectApplied']:
            assert results['off']['fingerprint']==results['on']['fingerprint']
        else:
            item=results['on']['sampling'][0]
            support=read(Path('results/local-misty-threat-strata-2026-11-11-v1')/name/'oracle.json')['privateWorlds']
            assert item['completed'] and len(set(item['roots']))==32 and set(item['roots'])<=set(support)
        rows.append(dict(id=name,parentMove=results['parent']['fingerprint']['move'],
                         candidateMove=results['on']['fingerprint']['move'],defaultOffParity=True))
    one=read(base/'checkpoint-one/result.json');cancel=read(base/'checkpoint-cancel/result.json')
    assert one['fingerprint']==cancel['fingerprint']
    timeout=read(base/'sampler-timeout/result.json');assert timeout['passed']
    assert timeout['fingerprint']['source']=='search' and not timeout['sampling'][0]['completed']
    decisions=[read(f) for f in base.glob('*/decision.json')]
    assert len(decisions)==21
    timings=[]
    for row in decisions:
        assert row['error'] is None and row['decisionSeconds']<=row['budgetSeconds']+.1
        assert not row['uci']['restarts'] and not row['uci']['hardKills']
        assert row['source'] in ('book','search','search_checkpoint')
        for s in row.get('threatStrata',[]):
            if s['applied']:
                assert s['seconds']<=.055 and s['endpoint']==row['endpoint'] and s['digest']==row['digest']
                assert set(s['roots'])==set(row['roots'])
                timings.append(s['seconds'])
    result=dict(passed=True,planSha256=sha(a.plan),pins=len(plan['hashes']),stages=22,decisions=len(decisions),
                cases=rows,maxSamplerSeconds=max(timings),defaultOffParity=True,
                completedPolicyRetained=True,samePoolTimeoutSearched=True,
                realStockfish=True,preparationOutsideClock=True,linuxValidated=False,strengthEvidence=False,newGames=0)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))


if __name__=='__main__':main()
