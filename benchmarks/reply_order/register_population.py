"""Replicate reply-depth measurements at the deployment clock on Fogitos's own games."""
import hashlib
import json
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().relative_to(ROOT)
BASE='sketch5-opponent-reply-order-2026-11-14-v1'
ID='sketch5-population-reply-order-2026-11-14-v1'


def read(path):
    return json.loads((ROOT/path).read_text())


def sha(path):
    return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()


def main():
    p=read(f'benchmarks/plans/{BASE}.json')
    archive=read('benchmarks/plans/local-submission-material-history-2026-11-13-v1.json')
    families=defaultdict(dict)
    for folder in map(Path,archive['gameFolders']):
        spec=read(folder/'spec.json')
        key=spec['opponent'],spec['seed']
        assert spec['color'] not in families[key]
        families[key][spec['color']]=folder
    cases=[]
    pins={name:h for name,h in p['hashes'].items() if not name.startswith('data/')}
    pins[str(HERE)]=sha(HERE)
    for index,((opponent,seed),pair) in enumerate(sorted(families.items())):
        assert set(pair)=={'black','white'}
        side=('white','black')[index%2]
        folder=pair[side]
        path=folder/'replay.json'
        frames=read(path)['frames']
        requested=(36,48,60)[index%3]
        last=len(frames)-3
        ply=min(requested,last)
        ply-=int((ply%2==0)!=(side=='white'))
        assert ply>=0
        cases.append(dict(index=index,id=folder.parent.name,path=str(path),sha256=sha(path),
                          side=side,ply=ply,requestedPly=requested,opponent=opponent,matchSeed=seed,
                          seed=2111492001+index))
        p['remoteHashes'][str(path)]=sha(path)
    assert len(cases)==36
    p.update(id=ID,output='results/'+ID,registeredAt=datetime.now(timezone.utc).isoformat(),
             iterations=None,cases=cases,hashes=pins,
             selection='All 36 original submission population seed/opponent families, one of each color pair in alternating order, 12 each versus Misty Resolve, auxiliary recovery, and Misty Idle Budget. Fixed target plies 36/48/60, last earlier own decision allowing reply if shorter. Use recorded private prefix and clock. Selection never reads outcomes or alternative moves. Historical population was previously audited for material and final decisions; no prior learned-reply trials on these families.',
             design='External-validity diagnostic after fixed-work public panel failed. Same release, model and instrumented native/learned/uniform selectors as the public trial. Use the ordinary untampered solver iteration/time policy on Fogitos own historical positions; cold reconstruction timed separately. Reference action was genuinely played by the submitted bot in the archived game. Equal expansion-prefix coverage and uncropped actual wall-clock coverage are both mandatory. This is not a reroll, and the earlier negative remains binding for the original population.',
             gate='Diagnostic only. Use identical implementation of the preceding registered coverage gate (at least 24 represented families, at least 6 with different selected leaves, +3 covered families over each control on equal work, improvement under ordinary clock, no decline in terminal coverage). Even a pass requires a separately designed intervention or independent release qualification: the public panel failed. Keep all failures, empty cases and cutoffs.')
    target=ROOT/'benchmarks/plans'/(ID+'.json')
    with target.open('x') as f:
        json.dump(p,f,indent=2);f.write('\n')
    print(len(cases),sorted({c['opponent'] for c in cases}), min(c['ply'] for c in cases))


if __name__=='__main__':
    main()
