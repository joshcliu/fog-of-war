"""Derive a replay fixture and its numerical reference from frozen held-out games."""
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys
import tarfile


def main(source, fit, offline, table, output):
    lines = []
    model = json.loads(fit.read_text())['models']['0-1']
    with tarfile.open(source) as tar:
        names = sorted(m.name for m in tar if m.name.startswith('v11rc7-') and m.name.endswith('.json.gz'))
        for name in names[::6]:
            frames = json.loads(gzip.decompress(tar.extractfile(name).read()))['frames']
            lines.append(f'GAME {name} {int(name.endswith("black.json.gz"))}')
            for ply, (a, b) in enumerate(zip(frames, frames[1:])):
                lines.append(b['move'] + ' ' + a['white' if ply % 2 == 0 else 'black'])
    payload = '\n'.join(lines) + '\n'
    rows = subprocess.run([offline, table, '--history'], input=payload, text=True, capture_output=True, check=True)
    def logit(p):
        p = min(1-1e-9, max(1e-9, p))
        return min(8., max(-8., math.log(p/(1.-p))))
    ref = {}
    for row in rows.stdout.splitlines():
        name,ply,g,legal,bad,mass,_,cap,seen,visible,men = row.split()
        if g != '0': continue
        x = [logit(int(bad)/int(legal)), logit(float(mass)), int(cap), int(seen), float(visible), int(men)]
        z = model['weights'][0] + sum(w*(v-m)/s for w,v,m,s in zip(model['weights'][1:], x, model['mean'], model['scale']))
        ref[f'{name} {ply}'] = 1/(1+math.exp(-z))
    output.mkdir(exist_ok=False)
    (output/'fixture.txt').write_text(payload)
    (output/'reference.json').write_text(json.dumps(ref))
    print(len(ref), 'quiet reference decisions')

if __name__ == '__main__': main(*map(Path,sys.argv[1:]))
