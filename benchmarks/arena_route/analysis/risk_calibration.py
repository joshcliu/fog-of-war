"""How often does the searched move actually lose the king at once, by its own-king share over all compatible boards?"""
import json,gzip,glob,sys,collections
B=collections.defaultdict(lambda:[0,0,0,0]); tot=[0,0]
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/*.row.json'):
        row=json.load(open(rowf))
        try: mets=[json.loads(l) for l in open(f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.candidate.jsonl")]
        except FileNotFoundError: continue
        white=row['color']=='white'; plies=row['plies']
        cand_lost=(row['points']==0 and row['reason']=='King capturable')
        # the losing move, if ours, is the last ply and it is our move
        last_is_ours=((plies-1)%2==0)==white
        for i,m in enumerate(mets):
            x=m.get('ownRiskSearched')
            if x is None or m.get('attackOverride') or m.get('layerOverride'): continue
            ply=2*i+(0 if white else 1)
            fatal=cand_lost and last_is_ours and ply==plies-1
            k='0' if x<=0 else '0-0.5%' if x<.005 else '0.5-2%' if x<.02 else '2-5%' if x<.05 else '5-15%' if x<.15 else '15-40%' if x<.4 else '40%+'
            b=B[k]; b[0]+=1; b[1]+=fatal
            least=m.get('ownRiskLeast',0); b[2]+= (m.get('ownRiskSafeMoves',0)>0); b[3]+=(m.get('overflowUpdates',0)>0 or bool(m.get('approximateBelief')))
            tot[0]+=1; tot[1]+=fatal
print(f"turns {tot[0]}, searched move lost the king at once on {tot[1]} ({100*tot[1]/max(tot[0],1):.2f}%)")
print(f"{'own-king share (uniform)':26s}{'turns':>8}{'share of turns':>16}{'lost at once':>14}{'share of all such losses':>26}{'had a zero-risk move':>22}{'after overflow':>16}")
for k in ('0','0-0.5%','0.5-2%','2-5%','5-15%','15-40%','40%+'):
    b=B[k]
    if b[0]: print(f"{k:26s}{b[0]:8d}{100*b[0]/tot[0]:15.1f}%{100*b[1]/b[0]:13.2f}%{100*b[1]/max(tot[1],1):25.1f}%{100*b[2]/b[0]:21.0f}%{100*b[3]/b[0]:15.0f}%")
