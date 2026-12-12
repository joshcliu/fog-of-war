import json,gzip,glob,sys,collections,math,statistics as st
sys.path.insert(0,'src')
import chess
from referee import FowBoard, fow_moves
A=collections.defaultdict(list)   # feature -> values, keyed by (group)
jumps=collections.Counter(); examples=[]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); stem=rowf[:-9]
        try:
            replay=json.load(gzip.open(stem+'.json.gz','rt'))
            mets=[json.loads(l) for l in open(f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.opponent.jsonl")]
        except FileNotFoundError: continue
        fr=replay['frames']; moves=[f['move'] for f in fr[1:]]
        opp_white=row['color']=='black'; side='white' if opp_white else 'black'; us=not opp_white
        b=FowBoard(); boards=[b.copy()]
        for u in moves: b.push(b.parse_uci(u)); boards.append(b.copy())
        ov=next((i for i,m in enumerate(mets) if m.get('overflowUpdates',0)>0),None)
        grp='overflow game' if ov is not None else 'no overflow'
        # features over opponent turns 8..(ov or 20)
        hi=ov if ov is not None else min(len(mets),22)
        for i in range(8,hi):
            ply=2*i+(0 if opp_white else 1)
            if ply>=len(fr): break
            bd=boards[ply].copy(); bd.turn=us
            mob=sum(1 for _ in bd.generate_pseudo_legal_moves())
            view=fr[ply][side]
            ours_seen=sum(1 for c in view if c.isalpha() and c.isupper()!=opp_white)
            unknown=view.count('?')
            # how many of our non-pawn pieces sit off the back rank
            A[(grp,'our legal moves')].append(mob); A[(grp,'our pieces they see')].append(ours_seen); A[(grp,'squares they cannot see')].append(unknown)
            A[(grp,'captures so far')].append(32-sum(1 for c in fr[ply]['board'] if c.isalpha()))
        # growth jumps
        for i in range(1,len(mets)):
            p0,p1=mets[i-1].get('positions',0),mets[i].get('positions',0)
            if p0>0 and p1>=30*p0 and p1>=50000 and mets[i].get('overflowUpdates',0)==mets[i-1].get('overflowUpdates',0):
                ply=2*i+(0 if opp_white else 1)
                if ply-1<0 or ply-1>=len(moves): continue
                our=moves[ply-1]; before=boards[ply-1]
                piece=before.piece_at(chess.parse_square(our[:2])).symbol().lower()
                cap=before.piece_at(chess.parse_square(our[2:4])) is not None
                v0=fr[ply-1][side]; v1=fr[ply][side]
                jumps['n']+=1; jumps['our move by '+piece]+=1; jumps['our move was a capture']+=cap; jumps['their view unchanged by our move']+=(v0==v1)
                # their own previous move reduced what they see?
                if ply-2>=0: jumps['their own last move lost sight (more ? squares)']+= fr[ply-1][side].count('?')>fr[ply-2][side].count('?')
                if len(examples)<6: examples.append((row['arm'],row['pair'],row['color'],i+1,p0,p1,our,piece))
print('opponent turns 9+ up to first overflow (or move 22):')
for f in ('our legal moves','our pieces they see','squares they cannot see','captures so far'):
    a=A[('overflow game',f)]; n=A[('no overflow',f)]
    print(f"  {f:26s} overflow games: mean {st.mean(a):6.2f}   no-overflow games: mean {st.mean(n):6.2f}")
print('\nturns where its board count jumped 30x or more to 50k+:',jumps['n'])
for k,v in sorted(jumps.items(),key=lambda kv:-kv[1]):
    if k!='n': print(f"  {k:48s} {100*v/max(jumps['n'],1):5.1f}%")
print('examples (arm,pair,color,opp move no., boards before, after, our move, piece):')
for e in examples: print('  ',e)
