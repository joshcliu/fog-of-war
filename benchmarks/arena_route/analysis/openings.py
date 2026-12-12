import json,gzip,glob,sys,collections
plain={'off','flat1','cap1'}
W1=collections.defaultdict(list); W2=collections.defaultdict(list); B1=collections.defaultdict(list); B2=collections.defaultdict(list)
n=0
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); replay=json.load(gzip.open(rowf[:-9]+'.json.gz','rt'))
        mv=[f['move'] for f in replay['frames'][1:]]
        if len(mv)<6: continue
        n+=1
        cw=row['color']=='white'
        white_plain = (not cw) or row['arm'] in plain      # white seat played by plain-v7-like bot
        black_plain = cw or row['arm'] in plain
        wpts = row['points'] if cw else 1-row['points']
        if white_plain:
            W1[mv[0]].append(wpts); W2[(mv[0],mv[2])].append(wpts)
        if black_plain:
            B1[(mv[0],mv[1])].append(1-wpts); B2[(mv[0],mv[1],mv[3])].append(1-wpts)
def show(title,D,k=12,minn=25):
    print(title)
    tot=sum(len(v) for v in D.values())
    for key,v in sorted(D.items(),key=lambda kv:-len(kv[1]))[:k]:
        if len(v)>=minn: print(f"   {' '.join(key) if isinstance(key,tuple) else key:22s} n={len(v):4d} ({100*len(v)/tot:4.1f}%)  score {100*sum(v)/len(v):5.1f}%")
print('games',n)
show('plain v7 as White: first move, and White score',W1)
show('plain v7 as White: first two own moves, and White score',W2)
show('plain v7 as Black: (White first move, Black reply), and Black score',B1)
show('plain v7 as Black: reply and second move, and Black score',B2,k=14)
