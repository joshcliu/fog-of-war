"""Reconstruct opponent-private examples from frozen first-party replay archives."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from memory_groups import inventory


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(mode, archive, program, table, dest, lock=None):
    if mode=='development':
        split, _ = inventory(archive,amended=True)
    elif mode=='test' and lock and lock.is_file():
        model=json.loads(lock.read_text())
        if not model['validationPassed']:
            raise ValueError('Validation failed; test remains sealed')
        if model['exporter']!=sha(program) or model['table']!=sha(table):
            raise ValueError('Frozen predictor mismatch')
    else:
        raise ValueError('Unknown stage or absent model lock')
    dest.mkdir()
    records={}
    validation_openings=set()
    training_openings=set()
    with tarfile.open(archive) as tar, tempfile.TemporaryFile(mode='w+t') as events:
        for m in tar:
            if not m.isfile() or not m.name.endswith('.json.gz'):
                continue
            p=Path(m.name)
            cohort=p.parts[0]
            if mode=='development':
                if split.get(m.name) not in ('train','validation'):
                    continue
                group=split[m.name]
            else:
                if cohort not in ('rc12-v10','rc12-v9','rc12-v8'):
                    raise ValueError(m.name)
                group='test'
            _,pair,color=p.name.split('.')[0].split('-')
            if color not in ('black','white'):
                raise ValueError(m.name)
            game=json.loads(gzip.decompress(tar.extractfile(m).read()))
            if game['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:
                raise ValueError(('Clock mismatch',m.name))
            frames=game['frames']
            opening=hashlib.sha256(' '.join(f['move'] for f in frames[1:9]).encode()).hexdigest()
            idx=len(records)
            if m.name in records:
                raise ValueError(('Duplicate',m.name))
            record=dict(index=idx,opponent=cohort.split('-')[-1],pair=cohort+'/'+pair,
                        group=group,opening=opening,actor='white' if color=='black' else 'black',
                        reason=game['reason'],clean=game['reason'] in (
                            'King capturable','Threefold repetition','50-move rule','No legal moves','Move limit reached'))
            records[m.name]=record
            if not record['clean']:continue
            if group=='train':training_openings.add(opening)
            if group=='validation':validation_openings.add(opening)
            print(idx,int(color=='black'),file=events)
            for i, (now,following) in enumerate(zip(frames,frames[1:])):
                if now['ply']!=i or following['ply']!=i+1:
                    raise ValueError(('Discontinuous history',m.name,i))
                print(now['white'],now['black'],following['move'],file=events)
            print('END',file=events)
        if training_openings & validation_openings:
            raise ValueError('Opening leakage')
        if mode=='development':
            clean_by_pair=defaultdict(list)
            for r in records.values():clean_by_pair[r['pair']].append(r)
            for pair,rs in clean_by_pair.items():
                if len(rs)!=2 or len({r['group'] for r in rs})!=1:
                    raise ValueError(('Unpaired development',pair))
        else:
            if Counter(r['opponent'] for r in records.values())!={'v10':200,'v9':100,'v8':100}:
                raise ValueError('Wrong release panel')
            used=set(model['developmentOpenings'])
            groups=defaultdict(list)
            for r in records.values():groups[r['pair']].append(r)
            for pair,rs in groups.items():
                if len(rs)!=2 or len({r['actor'] for r in rs})!=2:
                    raise ValueError(('Unpaired test',pair))
                novel=all(r['clean'] and r['opening'] not in used for r in rs)
                for r in rs:r['novelPair']=novel
        events.seek(0)
        with tempfile.TemporaryFile(mode='w+t') as raw:
            subprocess.run([program,table],stdin=events,stdout=raw,check=True)
            raw.seek(0)
            probability=[];masks=[];games=[];turns=[];choices=[];sizes=[]
            for line in raw:
                game,turn,chosen,*moves=line.split()
                values=list(map(float,moves[::2]))
                if abs(sum(values)-1)>1e-6 or min(values)<=0 or int(chosen)>=len(values):
                    raise ValueError(('Invalid probabilities',game,turn))
                games.append(int(game));turns.append(int(turn));choices.append(int(chosen));sizes.append(len(values))
                probability.extend(values);masks.extend(map(int,moves[1::2]))
    np.savez_compressed(dest/'moves.npz',game=np.array(games,np.int32),turn=np.array(turns,np.int32),
        chosen=np.array(choices,np.int32),sizes=np.array(sizes,np.int32),base=np.array(probability,np.float64),
        mask=np.array(masks,np.uint16))
    meta=dict(records=records,archive=sha(archive),table=sha(table),exporter=sha(program),rows=len(games),
              exclusions=dict(Counter(r['reason'] for r in records.values() if not r['clean'])),
              developmentOpenings=sorted(training_openings|validation_openings))
    (dest/'inventory.json').write_text(json.dumps(meta,separators=(',',':')))
    print(mode,len(records),len(games),len(probability),meta['exclusions'])


if __name__=='__main__':
    prepare(sys.argv[1],*map(Path,sys.argv[2:]))
