import json,gzip,glob,sys,collections
sys.path.insert(0,'src')
import chess
from referee import FowBoard, observation
VAL={chess.PAWN:1,chess.KNIGHT:3,chess.BISHOP:3,chess.ROOK:5,chess.QUEEN:9,chess.KING:0}
def mat(b,c): return sum(VAL[p.piece_type] for p in b.piece_map().values() if p.color==c)
run=sys.argv[1]
S=collections.defaultdict(collections.Counter)
for rowf in sorted(glob.glob(f'{run}/games/*.row.json')):
    row=json.load(open(rowf)); arm=row['arm']; color=row['color']; white=color=='white'
    stem=rowf[:-9]
    replay=json.load(gzip.open(stem+'.json.gz','rt'))
    moves=[f['move'] for f in replay['frames'][1:]]
    try: mets=[json.loads(l) for l in open(f"{run}/metrics/{arm}-{row['pair']:03d}-{color}.candidate.jsonl")]
    except FileNotFoundError: continue
    # boards before each ply
    b=FowBoard(); boards=[b.copy()]
    for u in moves:
        b.push(b.parse_uci(u)); boards.append(b.copy())
    c=S[arm]; c['games']+=1; c['points']+=row['points']
    # unseen attacks delivered by each side (truth)
    for ply,u in enumerate(moves):
        after=boards[ply+1]; mover=boards[ply].turn; defender=not mover
        k=after.king(defender)
        if k is None: continue
        att=list(after.attackers(mover,k))
        if not att: continue
        view=observation(after,defender)
        silent=not any(view[s]!='?' for s in att)
        who='cand' if mover==white else 'opp'
        if silent:
            c[who+' unseen attacks']+=1
            if ply+1==len(moves)-1 and replay['reason']=='King capturable' and ((replay['result']=='1-0')==mover): c[who+' unseen attacks won at once']+=1
    for i,m in enumerate(mets):
        if not (m.get('attackOverride') or m.get('layerOverride')): continue
        ply=2*i+(0 if white else 1)
        if ply>=len(moves): continue
        c['overrides']+=1
        after=boards[ply+1]; k=after.king(not white)
        att=list(after.attackers(white,k)) if k is not None else []
        view=observation(after,not white)
        real=bool(att) and not any(view[s]!='?' for s in att)
        seen_check=bool(att) and not real
        c['override was a real unseen attack']+=real; c['override was a visible attack']+=seen_check; c['override attacked nothing']+=not att
        to=chess.parse_square(moves[ply][2:4])
        # outcome next ply
        if ply+1<len(moves):
            nxt=boards[ply+1].parse_uci(moves[ply+1]) if False else chess.Move.from_uci(moves[ply+1])
            captured = nxt.to_square==to
            c['moved piece captured next ply']+=captured
            if captured: c['material lost that way']+=VAL[boards[ply+1].piece_at(to).piece_type]
            if real and ply+1==len(moves)-1 and replay['reason']=='King capturable' and ((replay['result']=='1-0')==white): c['real unseen attack won at once']+=1
        else:
            # our override move ended the game: we lost by exposing our king, or other
            if replay['reason']=='King capturable' and ((replay['result']=='1-0')!=white): c['override lost our own king']+=1
        # material swing over the following 4 plies
        j=min(ply+5,len(boards)-1)
        c['material swing 4 plies later (sum)']+= (mat(boards[j],white)-mat(boards[j],not white))-(mat(boards[ply],white)-mat(boards[ply],not white))
        sh=m.get('attackBestShare',m.get('attackBest',0)); c['share sum']+=sh
        c['override on a turn with own-king risk >=5%']+= (m.get('ownRiskSearched',0)>=.05)
for arm in sorted(S):
    c=S[arm]; g=c['games']; o=max(c['overrides'],1)
    print(f"\n{arm}: games {g}, score {100*c['points']/g:.1f}%")
    print(f"  unseen attacks per game: candidate {c['cand unseen attacks']/g:.2f} (won at once {100*c['cand unseen attacks won at once']/max(c['cand unseen attacks'],1):.0f}%), opponent {c['opp unseen attacks']/g:.2f} (won at once {100*c['opp unseen attacks won at once']/max(c['opp unseen attacks'],1):.0f}%)")
    if c['overrides']:
        print(f"  overrides per game {c['overrides']/g:.2f}; mean claimed share {c['share sum']/o:.2f}; really unseen attack {100*c['override was a real unseen attack']/o:.0f}%, visible attack {100*c['override was a visible attack']/o:.0f}%, attacked nothing {100*c['override attacked nothing']/o:.0f}%")
        print(f"  overrides made on turns where the searched move risked our king on 5%+ of boards: {100*c['override on a turn with own-king risk >=5%']/o:.0f}%")
        print(f"  real unseen attacks from overrides won at once: {c['real unseen attack won at once']} of {c['override was a real unseen attack']}; moved piece captured next ply {100*c['moved piece captured next ply']/o:.0f}% (avg value {c['material lost that way']/max(c['moved piece captured next ply'],1):.1f}); override lost own king {c['override lost our own king']}; mean material swing after 4 plies {c['material swing 4 plies later (sum)']/o:+.2f}")
