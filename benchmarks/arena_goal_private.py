"""Fetch a bounded set of our own arena logs; never persist credentials."""
import argparse
from datetime import datetime, timezone
import getpass
import hashlib
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('games', nargs='+')
    args = parser.parse_args()
    if not 1 <= len(args.games) <= 4 or len(set(args.games)) != len(args.games):
        raise ValueError('One to four distinct already selected games required')
    selected = json.loads((args.directory/'replay-selection.json').read_text())
    own = {r['id'] for r in selected['selected'] if r['team'] == 'Fogitos'}
    if not set(args.games) <= own:
        raise ValueError('Only our selected game logs may be fetched')
    output = args.directory/'private'
    output.mkdir(mode=0o700, exist_ok=True)
    if any((output/(game+'.json')).exists() for game in args.games):
        raise FileExistsError('Existing private evidence; no refetch or overwrite')
    token = getpass.getpass('Fogitos team token (not saved): ').strip()
    if not token or any(c.isspace() for c in token):
        raise ValueError('Invalid credential shape')
    records = []
    for i, game in enumerate(args.games):
        if i:
            time.sleep(1.1)
        request = Request('https://6s890.lids.mit.edu/api/games/'+game+'/logs',
                          headers={'Authorization': 'Bearer '+token})
        try:
            with urlopen(request, timeout=30) as response:
                data = json.load(response)
        except HTTPError as error:
            # No credential retries and no response body printed.
            raise SystemExit('Private log request failed, HTTP '+str(error.code)) from None
        serialized = json.dumps(data, indent=2).replace(token, '[REDACTED]')+'\n'
        path = output/(game+'.json')
        with path.open('x') as handle:
            handle.write(serialized)
        path.chmod(0o600)
        records.append(dict(game=game, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                            bytes=path.stat().st_size))
        print(game, 'private log saved', flush=True)
    receipt = dict(checkedAt=datetime.now(timezone.utc).isoformat(), files=records,
                   credentialSaved=False, codeSha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (output/'receipt.json').open('x') as handle:
        json.dump(receipt, handle, indent=2)
        handle.write('\n')


if __name__ == '__main__':
    main()
