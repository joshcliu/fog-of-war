"""Build a seat-aware RC from the locked Linux ZIP without rebuilding native code."""
import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile


def replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError('Unexpected release source at '+before[:60])
    return source.replace(before, after)


def build(parent, target, plan):
    with ZipFile(parent.with_suffix('.zip')) as original:
        files = {n:original.read(n) for n in original.namelist() if not n.endswith('/')}
        launch = files['launch.py'].decode()
        marker = '    print(json.dumps(dict(checkpoint="fogitos-v11-rc12c", seed=seed, thp=thp, settings=settings)),\n          file=sys.stderr, flush=True)'
        launch = replace(launch, marker, '    os.environ["FOGITOS_SEAT_RECEIPT"] = json.dumps(dict(checkpoint='
                         +repr('fogitos-'+target.name)+', seed=seed, thp=thp, settings=settings))')
        files['launch.py'] = launch.encode()
        player = files['player.py'].decode()
        anchor = '    side,_,_=input().split()'
        code = """
    if side not in ('w','b'):
        raise ValueError('Unknown arena seat')
    receipt = json.loads(os.environ.pop('FOGITOS_SEAT_RECEIPT'))
    if side == 'w':
        overrides = WHITE_SETTINGS
        os.environ.update(overrides)
        receipt['settings'].update(overrides)
    receipt['side'] = side
    print(json.dumps(receipt),file=sys.stderr,flush=True)
""".replace('WHITE_SETTINGS',repr(plan['whiteOverrides']))
        files['player.py'] = replace(player,anchor,anchor+code.rstrip()).encode()
        files['README.md'] += (b'\n## Fogitos v11-RC16 White\n\nWhite reserves 32 of 128 fresh roots for the heaviest boards and uses half the RC12c Stockfish coefficients for opponent moves. Black uses the stock RC12c settings. The release uses the original RC12c worker and models on both seats.\n')
        changed = [n for n,b in files.items() if original.read(n)!=b]
        if set(changed) != {'player.py','launch.py','README.md'}:
            raise ValueError(('Unexpected package changes',changed))
        files['SHA256SUMS'] = ''.join(hashlib.sha256(b).hexdigest()+'  '+n+'\n'
            for n,b in sorted(files.items()) if n!='SHA256SUMS').encode()
        archive=target.with_suffix('.zip')
        with ZipFile(archive,'x') as output:
            for entry in original.infolist():
                if not entry.is_dir():
                    output.writestr(entry,files[entry.filename])
    target.mkdir()
    subprocess.run(['unzip','-qq',str(archive),'-d',str(target)],check=True)
    subprocess.run(['bash','build.sh'],cwd=target,stdout=subprocess.DEVNULL,check=True)
    return dict(package=target.name,sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
                nativeSHA256=hashlib.sha256(files['bin/brain']).hexdigest(),changed=sorted(changed))

