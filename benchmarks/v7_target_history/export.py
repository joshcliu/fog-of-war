"""Extract causal frozen-target action examples from completed development fork pairs."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import tempfile

COLORS = ('white', 'black')
UCI = re.compile('[a-h][1-8][a-h][1-8][nbrq]?')


def private_events(frames, side, landmark_ply):
    """An observe event precedes each action label. Never serialize a rival action."""
    color = COLORS[side]
    assert 0 <= landmark_ply < len(frames)-1
    events = []
    for ply,frame in enumerate(frames):
        if frame['ply'] != ply:
            raise ValueError('noncontiguous private trajectory')
        view = frame[color]
        if len(view)!=64 or set(view) - set('KQRBNPkqrbnp-?'):
            raise ValueError('invalid private observation')
        # Only our own clock appears, and only when our policy can read it.
        events.append(['observe',view])
        if ply%2 == side and ply+1 < len(frames):
            action = frames[ply+1]['move']
            if not UCI.fullmatch(action):
                raise ValueError('invalid recorded own action')
            events.append(['decision',frame['clocks'][side],ply>landmark_ply])
            events.append(['own',action])
    return events


def action_examples(events):
    """A yielded prefix ends before its action is appended to the player's memory."""
    prefix = []
    for i,event in enumerate(events):
        if event[0]=='decision' and event[2]:
            assert events[i+1][0]=='own'
            yield (*prefix,('bank', event[1])), events[i+1][1]
        if event[0] in ('own','observe'):
            prefix.append(tuple(event))
        elif event[0]=='decision':
            prefix.append(('bank',event[1]))
        else:
            raise ValueError('unexpected event type')


def export(source, destination):
    manifest = json.loads((source/'protocol.json').read_bytes())
    if destination.exists():
        raise FileExistsError(destination)
    if not (source/'result.json').is_file():
        raise ValueError('the full collector must close before dataset publication')
    if (source/'failure.json').exists() or json.loads((source/'result.json').read_bytes())['forfeits']:
        raise ValueError('review operational failures before data publication')
    records = [json.loads(line) for line in (source/'forks-closed.jsonl').read_bytes().splitlines()]
    expected = {s['index']:s for s in manifest['origins']}
    assert len(records)==len(expected) and all(e['ok'] for e in records)
    assert sorted(e['row']['index'] for e in records)==sorted(expected)
    counts = Counter()
    destination.parent.mkdir(parents=True,exist_ok=True)
    # Unique temporary directory and fail-if-present hard link keep partial exports private.
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        output = Path(tmp)/'events.gz'
        with output.open('xb') as raw, gzip.GzipFile(filename='',mode='wb',fileobj=raw,mtime=0) as stream:
            for rec in sorted(records,key=lambda e:e['row']['index']):
                row=rec['row']
                spec=expected[row['index']]
                if spec['split']!='development' or not row['enrolled']:continue
                assert row['side']==spec['side'] and row['block']==spec['block']
                side=1-spec['side']
                # Every sibling from this opening, both focal seats, stays in one partition.
                split='validation' if spec['block']//4%4==0 else 'train'
                entry=source/'forks'/str(row['index'])
                origin=2*(spec['turn']-1)+spec['side']
                for rep in range(len(spec['futureSeeds'])):
                    for arm in ('native','alternative'):
                        blob=(entry/f'{arm}-{rep}.json.gz').read_bytes()
                        game=json.loads(gzip.decompress(blob))
                        assert game['outcome']==row['replicates'][rep]['outcomes'][arm]
                        assert game['frames'][origin+1]['move']==row[arm]
                        events=private_events(game['frames'],side,origin)
                        n=sum(e[0]=='decision' and e[2] for e in events)
                        header=dict(block=spec['block'],index=spec['index'],sourceHash=hashlib.sha256(blob).hexdigest(),
                                    side=COLORS[side],split=split,arm=arm,replicate=rep)
                        stream.write((json.dumps(dict(header=header,events=events),separators=(',',':'))+'\n').encode())
                        counts[split+'Traces']+=1
                        counts[split+'Labels']+=n
        destination.hardlink_to(output)
    return dict(counts)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    print(json.dumps(export(args.source,args.destination)))
