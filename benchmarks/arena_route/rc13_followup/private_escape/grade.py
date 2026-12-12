"""Grade the private continuation policy and verify its oracle against the course referee."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

from_path = Path(__file__).resolve().parent
artifacts = from_path.parents[3] / "results/arena-route"
oracle_path = artifacts / "rc13-terminal-escape-horizon-20261130-v1/referee-witnesses.json.gz"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(probe, out, sources):
    oracle = json.loads(gzip.decompress(oracle_path.read_bytes()))
    if {p.name: sha(p) for p in sources} != oracle['sources']:
        raise ValueError('Wrong archive')
    wire = []
    for path in sources:
        with tarfile.open(path) as tar:
            for m in tar:
                entry = Path(m.name)
                if not m.isfile() or not m.name.endswith('.json.gz'): continue
                arm, pair, seat = entry.name.split('.')[0].split('-')
                opponent = 'v10' if len(entry.parts)==1 else entry.parts[0].split('-')[-1]
                key = '/'.join([arm,opponent,pair,seat])
                if key not in oracle['matches']: continue
                g = json.loads(gzip.decompress(tar.extractfile(m).read()))
                frames = g['frames']
                if frames[-1]['move']!=oracle['matches'][key]['played']: raise ValueError(key)
                wire.append(key)
                for before, after in zip(frames[:-3],frames[1:]):
                    wire.append(' '.join((before['white'],before['black'],after['move'])))
                anchor, current = frames[-3:-1]
                wire.append(' '.join((anchor['white'], anchor['black'], 'ANCHOR')))
                wire.append(' '.join((current['move'],current[seat])))
    result = subprocess.run([probe], text=True, input='\n'.join(wire)+'\n',stdout=subprocess.PIPE,check=True)
    groups = defaultdict(Counter)
    examples = {}
    for line in result.stdout.splitlines():
        key, worlds, *sets = line.split()
        if key in examples: raise ValueError(key)
        sets = [set() if s=='-' else set(s.rstrip(',').split(',')) for s in sets]
        oracle_single, private_single, oracle_all, private_all = sets
        source = oracle['matches'][key]
        expected = {m for m,value in source['actions'].items() if value['immediate'] and value['forcing'] is None}
        if expected!=oracle_single or not private_all<=private_single<=expected or not private_all<=oracle_all<=expected:
            raise ValueError(('Witness disagreement',key,sorted(expected),sets))
        if int(worlds)==1 and (private_all!=private_single or oracle_all!=expected):
            raise ValueError(('Single-world mismatch',key))
        group=groups['/'.join(key.split('/')[:2])]
        group['kingLosses']+=1
        group['immediatelyEscapable']+=source['immediate']>0
        group['trueOracle']+=bool(expected)
        group['truePrivate']+=bool(private_single)
        group['allOracle']+=bool(oracle_all)
        group['allPrivate']+=bool(private_all)
        group['allPrivateMulti']+=bool(private_all) and int(worlds)>1
        group['multiAmongTrueOracle']+=bool(expected) and int(worlds)>1
        group['actionCountTrueOracle']+=len(expected)
        group['actionCountAllOracle']+=len(oracle_all)
        group['actionCountAllPrivate']+=len(private_all)
        examples[key]=dict(compatible=int(worlds),totalMenu=len(source['actions']),played=source['played'],
            trueOracle=sorted(expected),truePrivate=sorted(private_single),allOracle=sorted(oracle_all),allPrivate=sorted(private_all))
    if set(examples)!=set(oracle['matches']):raise ValueError('Missing games')
    passed=all(g['allPrivate']>=g['trueOracle']/2 and g['allPrivateMulti']>=8 for g in (groups['A3/v10'],groups['rc12/v10']))
    data=dict(passed=passed,summary=groups,positions=examples,inputs=oracle['sources'],
        hashes={p.name:sha(p) for p in (probe,oracle_path,from_path/'protocol.json',from_path/'probe.cpp',Path(__file__))})
    with (out/'decision.json.gz').open('xb') as f:f.write(gzip.compress(json.dumps(data,separators=(',',':')).encode(),mtime=0))
    print(json.dumps(dict(passed=passed,groups=groups),indent=2))


if __name__=='__main__':
    run(Path(sys.argv[1]),Path(sys.argv[2]),list(map(Path,sys.argv[3:])))
