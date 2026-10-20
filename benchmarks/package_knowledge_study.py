"""Archive complete knowledge-study matches, private-history diagnostics, and sources."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'benchmarks')]
from analyze_games import analyze,read_metrics
from summarize_match_plan import collect


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plans',type=Path,nargs='+')
    p.add_argument('--output',type=Path,default=ROOT/'benchmarks/studies/knowledge-2026-10-20')
    args=p.parse_args()
    archive={'plans':{},'batches':{},'frozenSources':{},'diagnostics':{}}
    concise={'plans':{},'totalGames':0}
    for path in args.plans:
        plan=json.loads(path.read_text());archive['plans'][path.name]=plan
        concise['plans'][path.name]=collect(path)
        for job in plan['jobs']:
            directory=ROOT/job['output'];study=json.loads((directory/'summary.json').read_text())
            assert len(study['games'])==job['games'],job['name']
            for game in study['games']:
                game['fullReplay']=json.loads((directory/game['replay']).read_text())
                game['opponentMetrics']=read_metrics(directory/f'{game["seed"]}-{game["color"]}-opponent-metrics.jsonl')
            archive['batches'][job['name']]={'study':study,'forensics':analyze(directory)}
            concise['totalGames']+=len(study['games'])
    for folder in ('knowledge-incumbent-7c79a6d','knowledge-v1','knowledge-v2'):
        root=ROOT/'results'/folder
        data={'snapshot':json.loads((root/'snapshot.json').read_text()),
              'buildManifest':json.loads((root/'reference/assets/obscuro-manifest.json').read_text()),
              'source':{str(p.relative_to(root)):p.read_text() for p in root.rglob('*')
                        if p.suffix in ('.py','.cpp','.hpp')}}
        for path,digest in data['buildManifest']['sourceSha256'].items():
            assert hashlib.sha256(data['source'][path].encode()).hexdigest()==digest
        assert data['buildManifest']['binarySha256']==data['snapshot']['files']['reference/assets/obscuro']
        archive['frozenSources'][folder]=data
    for batch in archive['batches'].values():
        config=batch['study']['config']
        for root_key,binary_key,source_key in (
                ('candidate_root','cppSha256','sourceSha256'),
                ('baseline_root','opponentCppSha256','opponentSourceSha256')):
            frozen=archive['frozenSources'][Path(config[root_key]).name]['buildManifest']
            assert config[binary_key]==frozen['binarySha256']
            for path,digest in frozen['sourceSha256'].items():
                assert config[source_key][path]==digest
    for name in ('knowledge-policy-prediction.json','knowledge-policy-fresh.json','knowledge-threat-retention-audit.json',
                 'knowledge-default-equivalence.json','knowledge-gate-equivalence.json',
                 'knowledge-selection.json','knowledge-override-audit.json',
                 'knowledge-screen-overrides.json','knowledge-v1-overrides.json','knowledge-gate-case-audit.json',
                 'knowledge-gate-equal-risk-audit.json','knowledge-gate-lower-risk-audit.json'):
        path=ROOT/'results'/name
        if path.exists():archive['diagnostics'][name]=json.loads(path.read_text())
    archive['verification']={name:(ROOT/'results'/name).read_text()
                             for name in ('knowledge-tests.log','knowledge-ubsan.log',
                                          'knowledge-v1-tests.log','knowledge-v1-ubsan.log')}
    archive['finalSourceSha256']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                                 for folder in ('native','benchmarks') for p in (ROOT/folder).iterdir()
                                 if p.suffix in ('.py','.cpp','.hpp')}
    packed=gzip.compress(json.dumps(archive,separators=(',',':')).encode(),mtime=0)
    args.output.with_suffix('.json.gz').write_bytes(packed)
    concise['archiveSha256']=hashlib.sha256(packed).hexdigest()
    concise['archive']=args.output.with_suffix('.json.gz').name
    args.output.with_suffix('.json').write_text(json.dumps(concise,indent=2)+'\n')
    print('Archived',concise['totalGames'],'games;',len(packed),'compressed bytes.')


if __name__=='__main__':main()
