import json,gzip,glob,sys,collections,math
sys.path.insert(0,'src')
import chess
from referee import FowBoard, observation
R=collections.defaultdict(lambda:[0,0]); xs=[];ys=[]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); stem=rowf[:-9]
        replay=json.load(gzip.open(stem+'.json.gz','rt'))
        moves=[f['move'] for f in replay['frames'][1:]]
        cw=row['color']=='white'; M={}
        for who,white in (('candidate',cw),('opponent',not cw)):
            try: M[white]=[json.loads(l) for l in open(f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.{who}.jsonl")]
            except FileNotFoundError: M[white]=[]
        # correlation of both sides' board counts at the same move number
        for i in range(8,min(len(M[True]),len(M[False]))):
            a,b=M[True][i].get('positions',0),M[False][i].get('positions',0)
            if a>0 and b>0: xs.append(math.log10(a)); ys.append(math.log10(b))
        b=FowBoard()
        for ply,u in enumerate(moves):
            mover=b.turn; b.push(b.parse_uci(u)); defender=not mover
            if ply+1>=len(moves): break
            if defender==cw and row['arm'] not in ('off','flat1','cap1'): continue    # defender must behave like plain v7
            k=b.king(defender)
            if k is None: continue
            att=list(b.attackers(mover,k))
            if not att or any(observation(b,defender)[s]!='?' for s in att): continue
            lost=(ply+1==len(moves)-1 and replay['reason']=='King capturable' and ((replay['result']=='1-0')==mover))
            am=M[mover][ply//2] if ply//2<len(M[mover]) else {}
            pos=am.get('positions',0)
            key='attacker lost track' if (am.get('empty') or pos==0) else 'attacker tracks <100' if pos<100 else '100-10k' if pos<10000 else '10k-1M' if pos<1000000 else '1M+'
            R[key][0]+=1; R[key][1]+=lost
            # unseen-for-how-long: plies since defender last saw the attacking piece's type anywhere? skip
n=len(xs); mx=sum(xs)/n; my=sum(ys)/n
cov=sum((x-mx)*(y-my) for x,y in zip(xs,ys)); vx=sum((x-mx)**2 for x in xs); vy=sum((y-my)**2 for y in ys)
print(f"correlation between the two sides' log board counts at the same move: {cov/math.sqrt(vx*vy):.2f} (n={n})")
print("defender lost at once, by how many boards the ATTACKER was tracking:")
for k in ('attacker tracks <100','100-10k','10k-1M','1M+','attacker lost track'):
    if R[k][0]: print(f"   {k:22s} n={R[k][0]:4d}  {100*R[k][1]/R[k][0]:5.1f}%")
