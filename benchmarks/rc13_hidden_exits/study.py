"""Run the registered RC13 experiment under remote_compute's source and compute locks."""
import concurrent.futures
import hashlib
import itertools
import json
import os
from pathlib import Path
import queue
import random
import shutil
import statistics
import subprocess
import sys
import threading
import time
import zipfile

SRC = Path(__file__).resolve().parent
ROOT = SRC.parents[1]
PLAN = json.loads((SRC / 'protocol.json').read_text())
OUT = ROOT / 'results' / PLAN['id']
ARENA = Path('/mnt/md0/jcliu/fow-arena-route')
PARENT = ARENA / 'release/v11-rc13'
OPPONENT = ARENA / 'release/v10-rc19'
BUILD = Path('/mnt/md0/jcliu') / PLAN['id']
COPY = BUILD / 'candidate'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, obj):
    with path.open('x') as handle:
        json.dump(obj, handle, indent=2)
        handle.write('\n')


def command(args, lane, log, cwd=None):
    with log.open('x') as output:
        subprocess.run(['taskset','-c',','.join(map(str,lane)),*map(str,args)],
                       stdout=output, stderr=subprocess.STDOUT, check=True, cwd=cwd,
                       timeout=2400)


def qualify(lane):
    for pkg in (PARENT, OPPONENT):
        archive=pkg.with_suffix('.zip')
        if sha(archive) != PLAN['packages'][pkg.name]:
            raise ValueError(f'Wrong archive: {pkg}')
        with zipfile.ZipFile(archive) as z:
            if z.read('SHA256SUMS') != (pkg/'SHA256SUMS').read_bytes():
                raise ValueError(f'Wrong manifest: {pkg}')
        subprocess.run(['sha256sum','--quiet','-c','SHA256SUMS'],cwd=pkg,check=True)
    for name, digest in PLAN['hashes'].items():
        if sha(ROOT/name)!=digest:
            raise ValueError(name)
    shutil.copytree(PARENT,COPY,ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(SRC/'hidden_exits.hpp', COPY/'native/hidden_exits.hpp')
    command(['patch','--fuzz=0','-p1','-i',SRC/'native.patch'],lane,OUT/'patch.log',COPY)
    command(['c++','-O3','-pthread','-std=c++17',COPY/'native/brain.cpp','-o',COPY/'bin/brain'],lane,OUT/'build.log')
    command(['c++','-O2','-pthread','-std=c++17','-I',COPY/'native',SRC/'geometry.cpp','-o',BUILD/'geometry'],lane,OUT/'geometry-build.log')
    command([BUILD/'geometry'],lane,OUT/'geometry.json')
    changed=[]
    sums=[]
    for line in (PARENT/'SHA256SUMS').read_text().splitlines():
        previous,name=line.split('  ',1)
        digest=sha(COPY/name)
        if digest!=previous: changed.append(name)
        sums.append(f'{digest}  {name}')
    if set(changed)!={'bin/brain','native/brain.cpp','native/search.hpp'}:
        raise ValueError(changed)
    sums.append(f'{sha(COPY/"native/hidden_exits.hpp")}  native/hidden_exits.hpp')
    (COPY/'SHA256SUMS').write_text('\n'.join(sums)+'\n')
    parity=ROOT/'benchmarks/v10_tactical_extension/parity.py'
    for n,pkg in enumerate((PARENT,COPY)):
        command([sys.executable,'-B',parity,pkg],lane,OUT/f'parity-{n}.log')
    vals=[json.loads((OUT/f'parity-{n}.log').read_text().splitlines()[-1]) for n in (0,1)]
    if vals[0]!=vals[1]: raise ValueError('Default-off behavior changed')
    # The original arena harness hardcodes v7 as the opponent's display name.
    source=ARENA/'src/runner.py'
    (BUILD/'runner.py').write_text(source.read_text().replace("else 'v7'","else 'submitted-v10'"))
    shutil.copy2(ARENA/'src/referee.py',BUILD/'referee.py')
    dump(OUT/'qualification.json',dict(parity=vals[0],candidateBrain=sha(COPY/'bin/brain'),
         candidateManifest=sha(COPY/'SHA256SUMS'),frozenArchives=PLAN['packages'],
         workingPackage=str(COPY),runner=sha(BUILD/'runner.py'),referee=sha(BUILD/'referee.py'),
         geometry=json.loads((OUT/'geometry.json').read_text())))


def paired_interval(values):
    rng=random.Random(27017)
    samples=sorted(sum(rng.choices(values,k=len(values)))/len(values) for _ in range(20000))
    return [samples[500],samples[19499]]


def stage(name, lanes):
    spec=PLAN['stages'][name]
    folder=OUT/name
    for sub in ('games','metrics','logs'): (folder/sub).mkdir(parents=True,exist_ok=False)
    jobs=queue.Queue()
    for p in range(spec['pairs']):
        arms=spec['arms'] if p%2==0 else list(reversed(spec['arms']))
        for color in ('white','black'):
            for arm in arms: jobs.put((p,color,arm))
    stop=threading.Event()
    def work(lane):
        while not stop.is_set():
            try: p,color,arm=jobs.get_nowait()
            except queue.Empty: return
            key=f'{arm}-{p:03d}-{color}'
            seed=spec['seed']+p
            args=[sys.executable,'-B',BUILD/'runner.py','game','--out',folder,'--arm',arm,
                  '--pair',p,'--color',color,'--cpus',','.join(map(str,lane)),'--python',sys.executable,
                  '--candidate',COPY if arm=='exits' else PARENT,'--opponent',OPPONENT,
                  '--candidate-seed',seed,'--opponent-seed',seed+1000000,
                  '--base',spec['clock'][0],'--increment',spec['clock'][1],'--opponent-metrics','1']
            if arm=='exits': args+=['--env',PLAN['flag']]
            try:
                command(args,lane,folder/'logs'/f'{key}.log')
                row=json.loads((folder/'games'/f'{key}.row.json').read_text())
                if row['infra'] or row['points'] is None: raise ValueError(row)
            except BaseException:
                stop.set()
                raise
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(lanes)) as ex:
        list(ex.map(work,lanes))
    summaries={}
    scores={}
    for arm in spec['arms']:
        rows=[json.loads(p.read_text()) for p in sorted((folder/'games').glob(f'{arm}-*.row.json'))]
        pairs={}
        for r in rows:
            key=(r['pair'],r['color'])
            assert key not in pairs and r['candidateSeed']==spec['seed']+key[0]
            assert r['opponentSeed']==r['candidateSeed']+1000000
            pairs[key]=r['points']
        assert set(pairs)==set(itertools.product(range(spec['pairs']),('white','black')))
        points=[(pairs[p,'white']+pairs[p,'black'])/2 for p in range(spec['pairs'])]
        scores[arm]=points
        hits=0; searches=0; elapsed=[]; expansions=[]
        for f in (folder/'metrics').glob(f'{arm}-*.candidate.jsonl'):
            for line in f.read_text().splitlines():
                v=json.loads(line)
                hits+=v.get('hiddenExitLeaves',0)
                if 'searchSeconds' in v:
                    searches+=1;elapsed.append(v['searchSeconds']);expansions.append(v['expansions'])
        summaries[arm]=dict(games=len(rows),points=sum(pairs.values()),paired95=paired_interval(points),
            white=sum(r['points'] for r in rows if r['color']=='white'),
            black=sum(r['points'] for r in rows if r['color']=='black'),
            wdl=[sum(r['points']==v for r in rows) for v in (1,.5,0)],
            failures=[r for r in rows if r['failedSide'] or r['reason'].lower().startswith(('time','bot','illegal'))],
            hiddenExitLeaves=hits,searches=searches,medianSearchSeconds=statistics.median(elapsed),
            medianExpansions=statistics.median(expansions))
    summary={'arms':summaries}
    if 'parent' in scores:
        diff=[a-b for a,b in zip(scores['exits'],scores['parent'])]
        summary.update(delta=statistics.mean(diff),delta95=paired_interval(diff))
    dump(folder/'summary.json',summary)
    return summary


def main():
    if any(k.startswith('FOW_') for k in os.environ): raise ValueError('Unexpected bot environment')
    OUT.mkdir(exist_ok=False)
    BUILD.mkdir(exist_ok=False)
    shutil.copy2(SRC/'protocol.json',OUT/'protocol.json')
    sys.path.insert(0,str(ARENA/'src'))
    import runner
    while True:
        lanes,load=runner.pick_lanes(30,allowed='64-127,192-255',busy_limit=.45)
        if lanes: break
        time.sleep(15)
    dump(OUT/'lanes.json',dict(lanes=lanes,load=load))
    qualify(lanes[0])
    safe=stage('safety',lanes)['arms']['exits']
    if safe['failures'] or not safe['hiddenExitLeaves']: raise ValueError('Safety gate failed')
    screen=stage('screen',lanes)
    a,b=screen['arms']['exits'],screen['arms']['parent']
    advance=(a['points']>=17 and a['points']>b['points'] and not (a['failures'] or b['failures']))
    conclusion='screen_below_gate'
    if advance:
        final=stage('confirmation',lanes)
        a,b=final['arms']['exits'],final['arms']['parent']
        success=a['points']>=140 and final['delta95'][0]>0 and not (a['failures'] or b['failures'])
        conclusion='confirmed' if success else 'confirmation_below_gate'
    dump(OUT/'decision.json',dict(result=conclusion))

if __name__=='__main__': main()
