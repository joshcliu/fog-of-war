"""Passive, independent checkpoint/policy/source audit after result fetch."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.private_checkpoint.wire import decode

def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    args=ap.parse_args();plan=read(args.plan);out=ROOT/plan['output'];gate=read(out/'gate.json')
    assert gate['passed'] and not read(out/'terminal.json')['failed']
    before=read(out/'inputs-before.json');assert before==read(out/'inputs-after.json')
    local=0
    for path,digest in before.items():
        if (ROOT/path).is_file():assert sha(ROOT/path)==digest,path;local+=1
    build=read(out/'build-manifest.json');assert build['hashes']==read(out/'build-after.json')
    assert build['protocolSha256']==sha(args.plan)
    prints=[read(out/('fingerprint-'+arm)/'result.json') for arm in ('frozen','parent','off')]
    assert prints[0]==prints[1]==prints[2]
    reports=[];decoded_count=0
    for i,c in enumerate(plan['cases']):
        rows={arm:read(out/f'case-{i:02d}-{arm}/result.json') for arm in ('parent','off','checkpoint')}
        assert len({r['available'] for r in rows.values()})==1
        observed=out/f'case-{i:02d}-checkpoint';r=rows['checkpoint']
        assert r['pending']['passed'] and r['pending']['nonzeroCursors']>0
        for p in observed.glob('*.bin'):
            decoded=decode(p.read_bytes());decoded_count+=1
            meta=p.with_suffix('.json')
            if meta.exists():assert read(meta)['sha256']==sha(p) and read(meta)['bytes']==p.stat().st_size
        if not r['available']:
            reports.append(dict(index=i,available=False));continue
        assert rows['parent']['fixed']==rows['off']['fixed']==r['fixed']
        target=read(observed/'target.json');tree=read(observed/'tree.json');private=read(observed/'private.json')
        decoded=decode((observed/target['beliefCheckpoint']).read_bytes())
        assert sha(observed/target['beliefCheckpoint'])==target['beliefSha256']
        assert target['features']==private['features'] and target['features']['ply']==c['ply']
        events=[[e['own'],e['move'],e['visible'],e['masks'],e['capture'],e['landing']] for e in decoded['events']]
        assert events==target['privateEvents']
        digest=hashlib.sha256(b'uci-misty-v5').digest()
        for e in events:digest=hashlib.sha256(digest+json.dumps(e,separators=(',',':')).encode()).digest()
        assert digest.hex()==target['digest']==r['fixed']['digest']
        assert decoded['transfer'] is None and not decoded['pending']
        # Verify every retained world matches the current private visible cells.
        # Both official wire strings and packed positions run a1..h8.
        codes=' PNBRQKpnbrqk'
        for world in decoded['output']:
            for j,observed_piece in enumerate(target['features']['view']):
                if observed_piece=='?':continue
                square=j
                code=(world['board'][square//16]>>(4*(square%16)))&15
                assert ('-' if code==0 else codes[code])==observed_piece
        root=tree['nodes'][str(tree['roots'][0])]
        actual={target['actionNames'][str(k)]:p for k,p in zip(root['keys'],root['probabilities'],strict=True)}
        assert actual==target['policy']==r['fixed']['policy']
        assert set(actual)<=set(target['features']['legal']) and abs(sum(actual.values())-1)<1e-9
        assert target['committedAction']==r['fixed']['move'] and not target['wholeControllerRestorable']
        reports.append(dict(index=i,available=True,worlds=len(decoded['output']),
            checkpointBytes=(observed/'post-decision.bin').stat().st_size,actions=len(actual),
            resumedQuanta=r['pending']['continuedQuanta']))
    assert len(reports)==6 and sum(r['available'] for r in reports)>=4
    for p in (out/'contracts').glob('*.bin'):
        decode(p.read_bytes());decoded_count+=1
    result=dict(passed=True,cases=reports,independentlyDecoded=decoded_count,localPins=local,
        remotePins=len(before),buildPins=len(build['hashes']),beliefOnly=True,strengthEvidence=False)
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
