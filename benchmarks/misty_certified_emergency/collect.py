"""Fetch only the preregistered Fogitos validation games and their own logs."""
import argparse
import getpass
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    args = p.parse_args(); plan = json.loads(args.plan.read_text())
    for name, digest in plan['pins'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    out = ROOT/plan['output']; out.mkdir(exist_ok=False)
    token = getpass.getpass('Fogitos team token (not saved): ').strip()
    if not token or any(c.isspace() for c in token):
        raise ValueError('Invalid credential shape')
    receipt = []
    for case in plan['cases']:
        for label, suffix in [('replay',''),('private','/logs')]:
            time.sleep(1.1)
            req = Request('https://6s890.lids.mit.edu/api/games/'+case['id']+suffix,
                          headers={'Authorization':'Bearer '+token} if suffix else {})
            try:
                with urlopen(req, timeout=30) as response:
                    data = json.load(response)
            except HTTPError as error:
                raise SystemExit('HTTP '+str(error.code)+'; no retry or replacement') from None
            assert data.get('id',data.get('game')) == case['id']
            if label == 'private':
                assert data['team'] == 'Fogitos' and data['side'] == case['side'] and data['available']
            else:
                assert data[case['side']] == 'Fogitos' and data[case['side']+'Version'] == 4
            text = json.dumps(data,indent=2).replace(token,'[REDACTED]')+'\n'
            path = out/(case['id']+'.'+label+'.json')
            with path.open('x') as handle: handle.write(text)
            path.chmod(0o600)
            receipt.append(dict(path=str(path.relative_to(ROOT)),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        print(case['id'],'saved',flush=True)
    with (out/'collection.json').open('x') as handle:
        json.dump(dict(files=receipt,credentialSaved=False),handle,indent=2);handle.write('\n')


if __name__ == '__main__': main()
