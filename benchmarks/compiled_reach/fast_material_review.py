"""Independent read-only audit of the closed bounded-initialization study."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    out=ROOT/'results/sketch5-fast-material-qualify-2026-11-18-v1'
    plan=read(out/'protocol.json');summary=read(out/'review.json')
    assert summary['passed'] and summary['decisions']==80 and not (out/'failure.json').exists()
    pins={**plan['hashes'],**plan['remoteHashes']}
    for n,h in pins.items():assert sha(ROOT/n)==h,n
    for kind,folder in [('package','memory'),('parent','parent')]:
        package=summary[kind];archive=ROOT/package['archive']
        assert sha(archive)==package['sha256']
        with ZipFile(archive) as z,ZipFile(ROOT/plan['baseArchive']) as base:
            manifest=json.loads(z.read('package-manifest.json'))
            assert manifest['candidate']==package['label'] and manifest['boundedBootstrap']
            assert manifest['memoryGrowth']==(kind=='package')
            assert manifest['baseArchiveSha256']==sha(ROOT/plan['baseArchive'])
            assert {n for n in z.namelist() if z.read(n)!=base.read(n)}==set(package['changedFiles'])
            for n,item in manifest['files'].items():
                assert hashlib.sha256(z.read(n)).hexdigest()==item['sha256']
                assert sha(out/folder/'package'/n)==item['sha256']
                if n.endswith('.so') or n.endswith('/stockfish'):assert z.read(n)==base.read(n)
    contract=read(out/'material-contract.json')
    assert contract['passed'] and contract['medianSpeedup']>=1.5 and contract['checks']>1000
    timed=[]
    for i,case in enumerate(plan['cases']):
        case=read(ROOT/case);rows={}
        for mode in plan['modes']:
            result=read(out/f'case-{i:02d}-{mode}.json');assert result['passed'] and result['mode']==mode
            r=result['turn'];rows[mode]=r
            assert r['error'] is None and r['iterations']>0
            assert bool(r.get('fastMaterial'))==(mode not in ('original','off','material_off'))
            assert r['endpoint']==r['ply']==case['ply']==r['snapshot']['endpoint']
            info=r['anytimeSearch']
            assert info['checkedEndpoint']==r['endpoint'] and info['checkedDigest']==r['digest']==r['snapshot']['digest']
            assert info['checkedMove']==r['move']==r['kingGuard']['output'] and r['kingGuard']['completed']
            assert r['decisionSeconds']<=r['budgetSeconds']+.05
            assert r['uci']['hardKills']==r['uci']['restarts']==0
            assert len(set(r['roots']))==len(r['roots'])==min(128,r['currentWorlds'])
            if mode not in ('original','off'):
                b=r['boundedBootstrap'];assert b['enabled'] and b['roots']==len(r['roots'])
                if mode in ('seed_deadline','seed_material'):assert b['material']==b['roots']
                if mode=='seed_deadline':assert b['cancelled']==1 and result['injected']==1
                assert r['bootstrapBlueprint']['enabled']
                if mode in ('bp_deadline','bp_material'):
                    assert result['injected']==1 and r['bootstrapBlueprint']['material']>0
                    assert r['bootstrapBlueprint']['cancelled']==int(mode=='bp_deadline')
            if mode=='timed':timed.append({k:r[k] for k in ('move','iterations','treeNodes','decisionSeconds','boundedBootstrap')})
        for a,b in [('original','off'),('on','parent'),('seed_deadline','seed_material'),('bp_deadline','bp_material'),('material_off','material_on')]:
            for k in ('move','iterations','treeNodes','roots','endpoint','digest','currentWorlds'):
                assert rows[a][k]==rows[b][k],(i,a,b,k)
            assert rows[a]['kingGuard']['values']==rows[b]['kingGuard']['values']
    startup=audit(sorted(out.glob('case-*.startup.jsonl')),1)
    assert startup['initializations']==80 and startup['maximumConcurrentStartup']==1
    assert all(x['error'] is None for x in startup['intervals'])
    wire,=[json.loads(l) for l in (out/'wire.jsonl').read_text().splitlines()]
    assert wire['error'] is None and wire['iterations']>0 and wire['kingGuard']['completed']
    assert wire['move']==wire['anytimeSearch']['checkedMove']
    assert wire['decisionSeconds']<=wire['budgetSeconds']+.05
    pins[str(Path(__file__).relative_to(ROOT))]=sha(Path(__file__))
    seals={str(p.relative_to(ROOT)):sha(p) for p in sorted(out.glob('*')) if p.is_file()}
    report=dict(passed=True,pins=pins,seals=seals,decisions=80,wireDecisions=1,
        package=summary['package'],parent=summary['parent'],timed=timed,
        materialContract=contract,strengthEvidence=False,rerunDecisions=0)
    dest=ROOT/'results/local-fast-material-review-2026-11-18-v1.json'
    with dest.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(dict(passed=True,pins=len(pins),seals=len(seals),decisions=80,timed=timed)))

if __name__=='__main__':
    with compute_slot('read-only bootstrap qualification review'):main()
