"""Compare a private repetition warning with subsequent game endings."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys
import tarfile


def square(coord):
    return 8*(int(coord[1])-1)+ord(coord[0])-ord('a')


def inspect(frames, color):
    own = str.isupper if color=='white' else str.islower
    offset = int(color=='black')
    last_men = None
    seen = Counter()
    warnings = {}
    for ply in range(offset,len(frames)-1,2):
        pre = frames[ply][color]
        action = frames[ply+1]['move']
        men = sum(own(c) for c in pre)
        if last_men is not None and men<last_men: seen.clear()
        last_men = men
        start, end = square(action[:2]), square(action[2:4])
        if not own(pre[start]): raise ValueError((ply,color,action,pre))
        irreversible = pre[start].lower()=='p' or (pre[end].isalpha() and not own(pre[end]))
        if irreversible:
            seen.clear()
            continue
        key = pre,action
        for threshold in (1,2):
            if threshold not in warnings and seen[key]>=threshold:
                warnings[threshold] = ply
        seen[key] += 1
    return warnings


def main(inputs):
    cohorts=defaultdict(list)
    for source in inputs:
        with tarfile.open(source) as t:
            for member in t:
                if not member.isfile() or not member.name.endswith('.json.gz'): continue
                path=Path(member.name)
                if len(path.parts)==1: group='A3-v10'
                elif path.parts[0].startswith('attack-confirm-'): group='A3-'+path.parts[0].split('-')[-1]
                elif path.parts[0].startswith('v11rc7-confirm-'): group='RC7-'+path.parts[0].split('-')[-1]
                else:continue
                game=json.loads(gzip.decompress(t.extractfile(member).read()))
                color='white' if path.name.endswith('white.json.gz') else 'black'
                frames=game['frames']; rep=game['reason']=='Threefold repetition'
                points={'1/2-1/2':.5,'1-0':float(color=='white'),'0-1':float(color=='black')}[game['result']]
                warnings=inspect(frames,color)
                # A board-placement repeat (with side to move) is a necessary upper
                # bound; unlike the referee's terminal label, it omits castling and ep.
                def after(p):
                    return sum(frames[q]['board']==frames[p+1]['board'] for q in range((p+1)%2,p+1,2))
                cohorts[group].append((path.name,color,rep,points,len(frames)-1,warnings,{k:after(p) for k,p in warnings.items()}))
    report={}
    for group,rows in cohorts.items():
        if len({v[0] for v in rows})!=len(rows):raise ValueError('Repeated game id')
        total=sum(r[2] for r in rows)
        arms={}
        for k in (1,2):
            triggered=[r for r in rows if k in r[5]]
            caught=sum(r[2] for r in triggered)
            imminent=sum(r[2] and r[4]-r[5][k]<=2 for r in triggered)
            arms[k]=dict(warnings=len(triggered),eventualThreefold=caught,immediateThreefold=imminent,
                platePreviouslyRepeated=sum(r[6][k]>=2 for r in triggered),drawRecall=caught/total if total else 0,
                immediatePrecision=imminent/len(triggered) if triggered else 0,
                outcomes=[sum(r[3]==v for r in triggered) for v in (1,.5,0)],
                seats={c:sum(r[1]==c for r in triggered) for c in ('white','black')})
        report[group]=dict(games=len(rows),threefold=total,arms=arms)
    test=report['RC7-v10']['arms'][2]
    print(json.dumps(dict(groups=report,passGate=test['drawRecall']>=.15 and test['immediatePrecision']>=.30),indent=2))

if __name__=='__main__': main(sys.argv[1:])
