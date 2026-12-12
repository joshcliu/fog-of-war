"""Export aligned off-path counts without opening the withheld seeds prematurely."""
import gzip
import hashlib
import json
from pathlib import Path
import sys


def extract(directory, final):
    rows = [json.loads(line) for line in (directory/'rows.jsonl').read_text().splitlines()]
    index = {(r['arm'],r['pair'],r['color']):r for r in rows}
    if len(index) != len(rows):
        raise ValueError('Duplicate clock-study slot')
    pairs = range(10,100) if final else range(10)
    completed = [p for p in pairs if all((a,p,c) in index for a in ('T2','T3') for c in ('white','black'))]
    if final and len(completed) != 90:
        raise ValueError('The 90 validation pairs are still sealed')
    games, errors = {}, {}
    for pair in completed:
        for arm in ('T2','T3'):
            for color in ('black','white'):
                r=index[arm,pair,color]
                key=f'{arm}-{pair:03d}-{color}'
                if r['failedSide'] or r['infra']:
                    errors[key]=r['reason']
                    continue
                raw=(directory/'games'/(key+'.json.gz')).read_bytes()
                replay=json.loads(gzip.decompress(raw))
                if (replay['timeControl']!={'baseSeconds':180,'incrementSeconds':2} or
                    replay['result']!=r['result'] or replay['reason']!=r['reason'] or
                    len(replay['frames'])!=r['plies']+1):
                    raise ValueError(('Replay mismatch',key))
                game={'replaySha256':hashlib.sha256(raw).hexdigest()}
                for side in ('candidate','opponent'):
                    seat=int(color=='black') ^ int(side=='opponent')
                    frames=replay['frames']
                    raw=(directory/'metrics'/(key+'.'+side+'.jsonl')).read_bytes()
                    turns=[json.loads(line) for line in raw.splitlines()]
                    plies=range(seat,len(frames)-1,2)
                    if len(plies)!=len(turns) or abs(frames[-1]['clocks'][seat]-r[side+'Clock'])>1e-4:
                        raise ValueError(('Trace count/final bank',key,side))
                    carry=[]
                    for turn,(ply,v) in enumerate(zip(plies,turns),1):
                        if (v['decision']!=turn or frames[ply+1]['move']!=v['move'] or
                            abs(frames[ply]['clocks'][seat]-v['bank'])>1e-4):
                            raise ValueError(('Mismatched private move or clock',key,side,turn))
                        if turn<=26:
                            off=v.get('offPathWorlds')
                            if off is None and not v.get('empty'):
                                raise ValueError(('Off-path count unavailable',key,side,turn))
                            if not 0 <= (off or 0) <= (v.get('carriedWorlds') or 0):
                                raise ValueError(('Inconsistent off-path count',key,side,turn))
                            # Use the same receipt format as the on-path grader.
                            carry.append([off or 0, bool(v.get('empty'))])
                    game[side]=dict(carry=carry,traceSha256=hashlib.sha256(raw).hexdigest())
                games[key]=game
    return dict(completedPairs=completed,games=games,excluded=errors)


if __name__=='__main__':
    if sys.argv[2] not in ('development','validation'):
        raise SystemExit('Choose development or validation')
    print(json.dumps(extract(Path(sys.argv[1]),sys.argv[2]=='validation'),separators=(',',':')))
