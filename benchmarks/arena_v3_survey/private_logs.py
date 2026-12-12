"""Read only our authenticated stderr; token is entered without echo and never saved."""
import getpass
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen
import sys

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/arena-fogitos-v3-monitor/private-survey'

def main():
    token=getpass.getpass('Fogitos team token (not saved): ')
    OUT.mkdir(exist_ok=True)
    for gid in sys.argv[1:]:
        path=OUT/(gid+'.json')
        if path.exists():
            print(gid, 'cached', flush=True)
            continue
        assert gid.isalnum() and len(gid)==8
        req=Request('https://6s890.lids.mit.edu/api/games/'+gid+'/logs',headers={'Authorization':'Bearer '+token})
        with urlopen(req, timeout=30) as response:
            data=json.load(response)
        # Credentials are never copied into files even if a service echoes them.
        serialized=json.dumps(data,indent=2).replace(token,'[REDACTED]')
        path.write_text(serialized+'\n')
        print(gid, 'saved', len(serialized), 'bytes', flush=True)
        time.sleep(1.1)

if __name__=='__main__':
    main()
