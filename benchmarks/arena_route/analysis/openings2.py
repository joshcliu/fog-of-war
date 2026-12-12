import json,gzip,glob,sys,collections
VAL={'p':1,'n':3,'b':3,'r':5,'q':9,'k':0}
def mat(b,w): return sum(VAL[c.lower()] for c in b if c.isalpha() and c.isupper()==w)
plain={'off','flat1','cap1'}
L=collections.defaultdict(list)
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); replay=json.load(gzip.open(rowf[:-9]+'.json.gz','rt'))
        fr=replay['frames']; mv=[f['move'] for f in fr[1:]]
        if len(mv)<16: continue
        cw=row['color']=='white'
        if not (cw or row['arm'] in plain): continue        # black seat must be plain v7
        wpts = row['points'] if cw else 1-row['points']
        m16=mat(fr[16]['board'],True)-mat(fr[16]['board'],False)
        for depth in (3,5,7):
            L[tuple(mv[:depth])].append((wpts,m16))
for depth in (3,5,7):
    print(f'--- lines by first {depth} plies (Black = plain v7): n, White score, White material lead at ply 16')
    rows=[(k,v) for k,v in L.items() if len(k)==depth and len(v)>=12]
    for k,v in sorted(rows,key=lambda kv:-len(kv[1]))[:14]:
        print(f"   {' '.join(k):44s} n={len(v):4d}  White {100*sum(x for x,_ in v)/len(v):5.1f}%  material {sum(y for _,y in v)/len(v):+.2f}")
