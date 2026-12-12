"""Recount matched updates and native-regeneration costs from archived stdout."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def main(out):
    plan = json.loads((out/'protocol.json').read_text())
    build = json.loads((out/'build.json').read_text())
    summary = json.loads((out/'summary.json').read_text())
    assert summary['ok'] and len(summary['rows']) == len(plan['cases']) == 11
    for arm, meta in build.items():
        for file,digest in meta['files'].items():
            assert sha(out/arm/file)==digest
        assert int(meta['control'].split()[-1])>0
    index = {r['seed']:r for r in summary['rows']}
    clocks, rec = [], []
    for case in plan['cases']:
        key=case['seed']
        r=index[key]
        assert r['ok'] and r['side']==case['side'] and r['mode']==case['mode']
        traces={}
        for arm in case['order']:
            d=out/str(key)/arm
            assert json.loads((d/'execution.json').read_text())['returncode']==0
            lines=[l.split() for l in (d/'stdout.txt').read_text().splitlines()]
            trace=[l for l in lines if l[0]=='T']
            traces[arm]=trace
            assert abs(float(trace[-1][4])-r['final'][arm]['seconds'])<1e-9
            if r['mode']=='recover':
                z=r['recovery']
                assert lines[-1][0]=='R' and int(lines[-1][-1])==z['endpoints']
                assert z['visited']==262144 and z['operations']==case['expectedSuffix'] and trace[-1][5]=='1'
                rec.append(dict(seed=key,bank=r['bank'],**z))
        if r['mode']=='clock':
            a,b=(traces[k] for k in ('original','cheap-first'))
            assert [l[:4]+l[5:] for l in a]==[l[:4]+l[5:] for l in b]
            ta,tb=(float(t[-1][4]) for t in (a,b))
            hist=[sum(float(l[4]) for l in t[:-1]) for t in (a,b)]
            clocks.append(dict(seed=key, side=r['side'], bank=r['bank'],before=ta,after=tb,
                               ratio=tb/ta,previousBeliefSeconds=hist,generated=int(a[-1][3]),
                               currentPositions=int(a[-1][1]),empty=a[-1][5]=='1',priorTurns=len(a)-1))
    assert len(clocks)==7 and len(rec)==4
    return dict(recoveries=rec,clocks=clocks,
                medianTimeRatio=statistics.median(c['ratio'] for c in clocks),
                faster=sum(c['after']<c['before'] for c in clocks),
                updateOverBank={t:sum(c[t]>=c['bank'] for c in clocks) for t in ('before','after')},
                recovered=sum(bool(c['endpoints']) for c in rec))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('study',type=Path);ap.add_argument('output',type=Path)
    args=ap.parse_args()
    data=main(args.study)
    with args.output.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')
    print(json.dumps({k:v for k,v in data.items() if k not in ('recoveries','clocks')}))
