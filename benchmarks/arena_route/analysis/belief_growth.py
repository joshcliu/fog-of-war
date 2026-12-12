import json,gzip,glob,sys,collections,math,statistics as st
T=collections.defaultdict(list); first_seen=[]; rows=[]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf)); stem=rowf[:-9]
        try:
            replay=json.load(gzip.open(stem+'.json.gz','rt'))
            mets=[json.loads(l) for l in open(f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.opponent.jsonl")]
        except FileNotFoundError: continue
        fr=replay['frames']; opp_white = row['color']=='black'; side='white' if opp_white else 'black'
        seen_ever=False; fs=None; caps=0; prev_total=32; overflow_turn=None
        for i,m in enumerate(mets):
            ply=2*i+(0 if opp_white else 1)
            if ply>=len(fr): break
            view=fr[ply][side]; board=fr[ply]['board']
            vis=sum(1 for c in view if c.isalpha() and c.isupper()!=opp_white)        # our pieces they see now
            total=sum(1 for c in board if c.isalpha()); caps=32-total
            unknown=sum(1 for c in view if c=='?')
            if vis and fs is None: fs=i+1
            pos=m.get('positions',0)
            if overflow_turn is None and m.get('overflowUpdates',0)>0: overflow_turn=i+1
            if pos>0 and not m.get('approximateBelief') and m.get('overflowUpdates',0)==0:
                T[(min(i//5,7), 'sees 0' if vis==0 else 'sees 1' if vis==1 else 'sees 2+')].append(math.log10(pos))
        rows.append(dict(first_seen=fs, overflow=overflow_turn, caps_by_15=None, opp_pts=1-row['points']))
print('opponent = stock v7. log10(boards it tracks) before any overflow, by its own move number and how many of our pieces it currently sees')
print(f"{'own moves':10s}"+''.join(f'{k:>22s}' for k in ('sees 0','sees 1','sees 2+')))
for b in range(8):
    line=f"{b*5+1:>3d}-{b*5+5:<6d}"
    for k in ('sees 0','sees 1','sees 2+'):
        v=T[(b,k)]; line+=f"{(f'{st.median(v):.1f} (n={len(v)})' if v else '-'):>22s}"
    print(line)
ov=[r for r in rows if r['overflow']]; no=[r for r in rows if not r['overflow']]
fs=lambda S:[r['first_seen'] if r['first_seen'] else 99 for r in S]
print(f"\ngames {len(rows)}; opponent overflowed in {len(ov)} ({100*len(ov)/len(rows):.0f}%)")
print('own move at which it first saw one of our pieces: median', st.median(fs(rows)), '| in overflow games', st.median(fs(ov)), '| in others', st.median(fs(no)))
for lo,hi in ((1,4),(5,8),(9,12),(13,99)):
    S=[r for r in rows if lo<=(r['first_seen'] or 99)<=hi]
    if S: print(f"  first sighting at its move {lo}-{hi if hi<99 else '+'}: {len(S)} games, opponent overflowed in {100*sum(bool(r['overflow']) for r in S)/len(S):.0f}%, opponent scored {100*sum(r['opp_pts'] for r in S)/len(S):.0f}%")
