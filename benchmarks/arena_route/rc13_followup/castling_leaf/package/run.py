"""Produce and verify a stock-clock RC13 maintenance checkpoint from the qualified Linux build."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = Path('/mnt/md0/jcliu/fow-arena-route')
PRIOR = ROOT/'runs/rc13-castling-leaf-repair-20261130-v1'
sys.path.insert(0, str(PRIOR/'lane_tools'))
from field import PY, verify, write
from trap_study import acquire, reserved

BASE = '7eae093c107873334381d59cd0f8d1523ba81574a06f3925bc67e70525e8dade'
BRAIN = 'c4a76374819dd99f67f40c4821482b02758be971b6ee3f4a16b7c2330e8e25ac'
NAME = 'fogitos-v11-rc13-castling-fix.zip'
SOURCES = ('native/runtime.hpp','native/adaptive.hpp','bin/brain')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def package():
    parent = ROOT/'release/v11-rc13'
    verify(parent, BASE)
    repair = json.loads((PRIOR/'decision.json').read_text())
    if not repair['passed'] or repair['brain'] != BRAIN:
        raise RuntimeError('Qualified worker missing')
    with zipfile.ZipFile(parent.with_suffix('.zip')) as z:
        entries = {i.filename:i for i in z.infolist()}
        data = {name:z.read(name) for name in entries}
    if len(entries) != 48:
        raise ValueError('Unexpected parent archive layout')
    for name in SOURCES:
        data[name] = (PRIOR/'repaired'/name).read_bytes()
    if digest(data['bin/brain']) != BRAIN or digest(data['native/runtime.hpp']) != repair['runtime']:
        raise ValueError('Patched binary or source mismatch')
    anchor = b'    "FOW_KING_CHECK": "1",'
    if data['launch.py'].count(anchor)!=1:raise ValueError('Unexpected release launcher')
    data['launch.py'] = data['launch.py'].replace(anchor,anchor+b'\n    "FOW_CASTLE_NO_PV": "1",')
    data['README.md'] += (b'\n## RC13 castling evaluation repair\n\nThis build enables the '
        b'explicit Stockfish terminal score for a fog-legal castling child that has no orthodox reply. '
        b'It uses the original RC13 clock settings.\n')
    data['SHA256SUMS'] = ''.join(digest(data[n])+'  '+n+'\n' for n in sorted(data) if n!='SHA256SUMS').encode()
    archive = HERE / NAME
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name in sorted(entries):
            i = entries[name]
            z.writestr(i, data[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    extract = HERE/'extracted'
    extract.mkdir()
    subprocess.run(['unzip','-q',archive,'-d',extract],check=True)
    subprocess.run(['bash','build.sh'],cwd=extract,check=True,stdout=subprocess.DEVNULL)
    collision = set(data)-{'SHA256SUMS','launch.py','README.md',*SOURCES}
    if any((extract/n).read_bytes()!=(parent/n).read_bytes() for n in collision):
        raise ValueError('Unexpected payload differences')
    wanted=runpy.run_path(str(parent/'launch.py'))['DEFAULTS']|{'FOW_CASTLE_NO_PV':'1'}
    if runpy.run_path(str(extract/'launch.py'))['DEFAULTS'] != wanted:
        raise ValueError('Release default differences')
    return archive, extract


def check(slot, pkg):
    sys.path.insert(0,str(ROOT/'src'))
    import referee
    lane, handles = slot
    out = {}
    for side in ('white','black'):
        board = referee.FowBoard()
        views = [referee.observation(board,side=='white')]
        if side=='black':
            board.push_uci('d2d4')
            views.append(referee.observation(board,False))
        legal = {m.uci() for m in referee.fow_moves(board)}
        data = '\n'.join(['fow',side[0]+' 180 2',*views,'180',''])
        cmd = ['taskset','-c',','.join(map(str,lane)),'prlimit','--as=8589934592','--','timeout','--kill-after=5s','45s',
               pkg/'run.sh','--seed','3271100001','--metrics',HERE/(side+'.metrics.jsonl')]
        run = subprocess.run(cmd, input=data, capture_output=True, text=True, cwd=pkg,
                             env={k:v for k,v in os.environ.items() if k!='PYTHONPATH' and not k.startswith('FOW_')},
                             pass_fds=tuple(f.fileno() for f in handles))
        (HERE/(side+'.stderr')).write_text(run.stderr)
        lines=run.stdout.splitlines()
        if run.returncode or len(lines)!=2 or lines[0]!='ready' or not lines[1].startswith('move ') or lines[1][5:] not in legal:
            raise ValueError((side,run.returncode,lines))
        row=json.loads((HERE/(side+'.metrics.jsonl')).read_text())
        if row['move']!=lines[1][5:] or row['decisionSource']!='search' or row.get('engineFailures',0):
            raise ValueError((side,'worker choice or engine failure'))
        out[side]=dict(move=row['move'],source=row['decisionSource'],iterations=row.get('iterations'),bank=row['bank'])
    return out


def main():
    with (HERE/'started.json').open('x') as f:json.dump({'pid':os.getpid()},f)
    archive, pkg=package()
    write(HERE/'progress.json',{'stage':'awaiting exclusive lane for packaged launch'})
    lanes=acquire(1,[])
    while not lanes:
        time.sleep(20)
        lanes=acquire(1,[])
    lane=lanes[0]
    while set(lane[0])&reserved():time.sleep(20)
    smoke=check(lane,pkg)
    write(HERE/'decision.json',dict(passed=True,archive=NAME,sha256=digest(archive.read_bytes()),
          size=archive.stat().st_size,base=BASE,brain=BRAIN,smoke=smoke,lane=lane[0]))
    write(HERE/'progress.json',{'stage':'verified'})


if __name__=='__main__':
    try:main()
    except Exception as e:
        write(HERE/'error.json',{'error':repr(e)})
        raise
