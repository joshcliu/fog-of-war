import json,gzip,glob,sys,collections
sys.path.insert(0,'src')
import chess
from referee import FowBoard, fow_moves, observation
def available(board):
    me=board.turn
    for mv in fow_moves(board):
        board.push(mv)
        mine=board.king(me); theirs=board.king(not me); ok=False
        if mine is not None and theirs is not None and not board.is_attacked_by(not me,mine):
            att=list(board.attackers(me,theirs))
            if att:
                view=observation(board,not me); ok=not any(view[s]!='?' for s in att)
        board.pop()
        if ok: return True
    return False
B=collections.defaultdict(collections.Counter)
for run in sys.argv[1:]:
    for rowf in glob.glob(f'{run}/games/share*.row.json'):
        row=json.load(open(rowf)); replay=json.load(gzip.open(rowf[:-9]+'.json.gz','rt'))
        moves=[f['move'] for f in replay['frames'][1:]]; white=row['color']=='white'
        try: mets=[json.loads(l) for l in open(f"{run}/metrics/{row['arm']}-{row['pair']:03d}-{row['color']}.candidate.jsonl")]
        except FileNotFoundError: continue
        b=FowBoard()
        for ply,u in enumerate(moves):
            if b.turn==white:
                i=ply//2
                if i<len(mets) and 'attackBestShare' in mets[i]:
                    s=mets[i]['attackBestShare']; a=available(b)
                    ph='plies 0-39' if ply<40 else 'plies 40+'
                    bk='0' if s<=0 else '0-0.2' if s<.2 else '0.2-0.5' if s<.5 else '0.5-0.8' if s<.8 else '0.8-1'
                    for key in ((ph,bk),('all',bk)):
                        B[key]['n']+=1; B[key]['avail']+=a
                    B[(ph,'_tot')]['avail']+=a; B[(ph,'_tot')]['n']+=1; B[('all','_tot')]['avail']+=a; B[('all','_tot')]['n']+=1
                elif i<len(mets):
                    ph='plies 0-39' if ply<40 else 'plies 40+'; a=available(b)
                    B[(ph,'no estimate (no boards)')]['n']+=1; B[(ph,'no estimate (no boards)')]['avail']+=a
            b.push(b.parse_uci(u))
for ph in ('plies 0-39','plies 40+','all'):
    tot=B[(ph,'_tot')]
    print(f"{ph}: turns {tot['n']}, real attack available on {100*tot['avail']/max(tot['n'],1):.1f}%")
    for bk in ('0','0-0.2','0.2-0.5','0.5-0.8','0.8-1','no estimate (no boards)'):
        c=B[(ph,bk)]
        if c['n']: print(f"   our estimated share {bk:24s} turns {c['n']:5d} ({100*c['n']/max(tot['n'],1):4.1f}%)   really available {100*c['avail']/c['n']:5.1f}%   share of all real opportunities {100*c['avail']/max(tot['avail'],1):5.1f}%")
