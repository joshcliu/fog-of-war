"""Build locked player-private cases. The grading file is opened only after predictions are sealed."""
from collections import defaultdict
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'vendor/mit-starter'))
import referee


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pack(paths, destination):
    plan=json.loads((HERE/'protocol.json').read_text())
    archive_dir=ROOT/'results/arena-route'
    ledger=archive_dir/'rc13-opening-returns-20261130-v1/verified-ledgers.tgz'
    if sha(ledger.read_bytes())!='bc9b56701fbc6375fb5e9d462721db964c46ba32b826de3a74b4b3b59fba2fc9':
        raise ValueError('Unverified source ledger')
    prior=archive_dir/'rc13-reply-hazard-20261129/reply-forecast-inputs.tgz'
    with tarfile.open(prior) as t:
        used={(c['opponent'],c['pair']) for c in json.loads(gzip.decompress(t.extractfile('cases.json.gz').read()))}
    rows=defaultdict(list)
    with tarfile.open(ledger) as t:
        for member in t:
            if member.isfile() and member.name.startswith('attack-confirm-'):
                op=Path(member.name).parts[0].rsplit('-',1)[1]
                for line in t.extractfile(member):
                    row=json.loads(line)
                    if row['arm']=='A3': rows[op,row['pair'],row['color']].append(row)
    archives=['a3e2156fde15f9f813754807ab93fe6b53e10be28ac0294a687f57b4768d86db','25f450edf9095e0b5787582394b3c7f576ecbf090c1f86817472e9a361e73cdc']
    panel={}
    for path,expected in zip(paths,archives,strict=True):
        if sha(path.read_bytes())!=expected:raise ValueError('Unexpected game archive')
        with tarfile.open(path) as t:
            for m in t:
                p=Path(m.name)
                if not m.isfile() or not p.name.startswith('A3-') or not p.name.endswith('.json.gz'):continue
                _,pair,color=p.name.split('.')[0].split('-')
                op='v10' if len(p.parts)==1 else p.parts[0].rsplit('-',1)[1]
                k=op,int(pair),color
                if k in panel:raise ValueError(('Repeated archive member',k))
                panel[k]=t.extractfile(m).read()
    if set(rows)!=set(panel):raise ValueError('Incomplete census')
    inputs=[];answers={};seen=set()
    for op,checkpoint in [('v10','fogitos-v10-rc19'),('v9','fogitos-v9-rc3'),('v8','fogitos-v8-rc2')]:
        numbers={p for o,p,c in panel if o==op and (op,p) not in used}
        eligible=[p for p in numbers if all(len(rows[op,p,c])==1 and not (rows[op,p,c][0]['infra'] or rows[op,p,c][0]['failedSide']) for c in ('white','black'))]
        eligible.sort(key=lambda p:sha(f"{plan['id']}/{op}/{p}".encode()))
        for i,p in enumerate(eligible[:10]):
            n=(12,24)[i%2]
            for color in ('white','black'):
                k=op,p,color
                name=f'{op}-{p:03}-{color}'
                g=json.loads(gzip.decompress(panel[k]));r=rows[k][0]
                other='white' if color=='black' else 'black'
                meta={c:json.loads(s.splitlines()[0]) for c,s in g['privateDiagnostics'].items()}
                score=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(color=='white'))
                if (g['id'] in seen or g[color]!='A3' or g['result']!=r['result'] or g['reason']!=r['reason'] or score!=r['points']
                    or meta[color]['seed']!=r['candidateSeed'] or meta[other]['seed']!=r['opponentSeed']
                    or meta[color]['checkpoint']!='fogitos-v11-rc11' or meta[other]['checkpoint']!=checkpoint or g['timeControl']!={'baseSeconds':180,'incrementSeconds':2}):
                    raise ValueError(('Mismatch with authoritative ledger',k))
                seen.add(g['id'])
                frames=g['frames'];index=2*(n-1)+int(color=='black')
                turns=[];answers[name]=None;own_view=None
                if index+2<len(frames):
                    b=referee.FowBoard()
                    for ply,f in enumerate(frames[:index+3]):
                        if ply:
                            move=referee.chess.Move.from_uci(f['move'])
                            if move not in referee.fow_moves(b):raise ValueError((k,ply,'illegal'))
                            b.push(move)
                        if f['ply']!=ply or any(f[s]!=referee.observation(b,s=='white') for s in ('white','black')):raise ValueError((k,ply,'POV'))
                    for j in range(int(color=='black'),index+1,2):
                        turns.append(dict(views=[f[color] for f in frames[max(0,j-1):j+1]],bank=frames[j]['clocks'][int(color=='black')],action=frames[j+1]['move']))
                    own_view=frames[index+1][color]
                    answers[name]=dict(view=frames[index+2][color],move=frames[index+2]['move'])
                inputs.append(dict(id=name,op=op,pair=p,color=color,seed=r['candidateSeed'],target=n,turns=turns,afterOwn=own_view))
    if len(inputs)!=60 or len(answers)!=60:raise ValueError('Panel is incomplete')
    files={n:(HERE/n).read_bytes() for n in ('protocol.json','install.py','readout.hpp','lab.py','grade.py','run.py','pack.py')}
    files['private.json.gz']=gzip.compress(json.dumps(inputs).encode(),mtime=0)
    files['grading.json.gz']=gzip.compress(json.dumps(answers).encode(),mtime=0)
    files['inputs.json']=json.dumps({n:sha(b) for n,b in sorted(files.items())}).encode()
    with destination.open('xb') as outfile,tarfile.open(fileobj=outfile,mode='w:gz') as out:
        for name,b in files.items():
            m=tarfile.TarInfo(name);m.size=len(b);out.addfile(m,io.BytesIO(b))
    print(json.dumps(dict(states=len(inputs),short=sum(not c['turns'] for c in inputs),digest=sha(destination.read_bytes()))))

if __name__=='__main__':pack(list(map(Path,sys.argv[1:-1])),Path(sys.argv[-1]))
