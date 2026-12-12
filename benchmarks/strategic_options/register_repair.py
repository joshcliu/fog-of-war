"""Keep the failed preflight, and verify a fresh protocol against its compiled Linux library."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.build import ARCHIVE, compose
from benchmarks.strategic_options.register import ID, write_new
from benchmarks.submission_composition.study import read,sha


def main():
    planpath=Path('benchmarks/plans')/(ID+'.json')
    p=read(ROOT/planpath)
    old=ROOT/p['output']
    assert read(old/'failure.json') and read(old/'progress.json')['stages']=={}
    assert not list(old.glob('*/*/game')) and not (old/'attempts.jsonl').exists()
    folder=ROOT/'results/local-strategic-options-2026-11-17-v1/package-repair'
    archived=folder/'original-build.py'
    changed='benchmarks/strategic_options/build.py'
    assert sha(archived)==p['hashes'][changed]
    library=old/'options.so'
    assert sha(library)==sha(old/'reproduction.so')
    p['hashes'].update({str(s.relative_to(ROOT)):sha(s) for s in (ROOT/changed,archived,Path(__file__),ROOT/planpath)})
    digest=compose(p,folder/ARCHIVE,library)
    with ZipFile(folder/ARCHIVE) as z:
        manifest=sha256(z.read('package-manifest.json')).hexdigest()
    p.update(id=ID+'-package2',output='results/'+ID+'-package2',
             registeredAt=datetime.now(timezone.utc).isoformat(),wireSeed=p['wireSeed']+10000,
             amendment='The parent manifest and wire labels differ. Only the archive composer uses the parent wire label now. Freeze the actual Linux binary and complete package manifest before dispatch. Zero previous games. All match seeds shifted by 10,000. Private strategy, resources and gates unchanged.',
             expectedPackageManifest=manifest,expectedLibrary=sha(library))
    seeds=set()
    for g in p['games']:
        before=g['seed']
        g['seed']+=10000
        g['id']=g['id'].replace(str(before),str(g['seed']))
        seeds.add(g['seed'])
    assert len(seeds)==40
    for path in (ROOT/'benchmarks/plans').glob('*.json'):
        if '844127' in path.read_text():
            oldp=read(path)
            if isinstance(oldp,dict):
                assert not any(r.get('seed') in seeds for r in oldp.get('games',[]) if isinstance(r,dict))
    write_new(ROOT/'benchmarks/plans'/(p['id']+'.json'),p)
    print('Qualified package content:',manifest,'Linux binary:',sha(library),'local ZIP:',digest)


if __name__=='__main__':
    with compute_slot('verify Linux option package and register repaired preflight'):
        main()
