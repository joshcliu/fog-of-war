"""Can a private move that locates the opposing king earn more terminal points?"""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import mean
import sys

from benchmarks.v7_target_structure import king_destinations, twin_histories as archive
from benchmarks.v7_alias_attack.local_check import referee

chess = referee.chess
ROOT = archive.ROOT
ID = 'local-v7-king-sighting-forks-2026-11-27-v1'
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
OUT = ROOT/'results'/ID
PANELS = {
    'origin': ('sketch5-v7-origin-forks-96-2026-11-23-v3',
               'results/sketch5-v7-origin-forks-96-2026-11-23-v3/selected.json'),
    'expert': ('sketch5-v7-expert-choice-forks-2026-11-22-v1',
               'results/greek-gift-opening-book-2026-11-21-v1/expert-choice-forks-roster.json'),
}


def read(path):
    with (gzip.open(path,'rt') if path.suffix=='.gz' else path.open()) as f:
        return json.load(f)


def roster(name):
    data = read(ROOT/PANELS[name][1])
    return data if name=='origin' else data['cases']


def register():
    pins = {}
    def pin(path):
        pins[str(path.relative_to(ROOT))] = archive.digest(path)
    for name,(study,listing) in PANELS.items():
        pin(ROOT/listing)
        folder = ROOT/'results'/study
        pin(folder/'protocol.json')
        assert len(roster(name))==24
        for i,_ in enumerate(roster(name)):
            case = folder/'forks'/str(i)
            for file in ['receipt.json', 'pair-0.json','pair-1.json',
                         *(f'r{j}-{a}.json.gz' for j in range(2) for a in ('native','expert'))]:
                pin(case/file)
    pin(Path(__file__).resolve())
    pin(Path(king_destinations.__file__).resolve())
    historical = ROOT/'results/local-v7-mixed-commit-2026-11-27-v1/result.json'
    pin(historical)
    parent = ROOT/'benchmarks/plans/local-v7-mixed-commit-2026-11-27-v1.json'
    pin(parent)
    archive.write(PLAN, dict(id=ID,pins=pins,panels=PANELS,seed=3591900001,
        question='Does a private choice which threatens more possible enemy king locations acquire new sightings and improve terminal points?',
        rule='Compare the two prespecified legal moves at each of 48 archived origins. Start with the known king square, propagate stay, steps and castling after every rival move, and intersect with every private sight. Give the remaining squares equal mass. After each proposed action count king locations certainly attacked even if every unknown ray square blocks. Prefer the alternative only on strictly greater coverage with both actions ordinary noncapturing, nonpromotion moves. Keep native on ties. Seal all actions before any grading. No access to true boards, future moves, rival observations or outcomes.',
        measure='24 early-versus-final search disagreements and 24 Greek-versus-v7 disagreements. Both tails use frozen v7. Two matched future streams per origin. Compare to the native-labelled proposal of each historical study, accounting for candidate identity. Verify prefixes, clock equality and independently replay terminal outcomes. Report new sightings, immediate wins and terminal game points. Include abstentions. Resample opening clusters within panel. These previously analyzed panels are retrospective.',
        gate='At least eight switches, two more real immediate king sightings, +0.05 terminal points per scheduled continuation and a strictly positive opening-cluster 95% lower bound. Otherwise do not promote this scoring rule to games.',
        census='Describe free checks in the 300 one-per-opening-seed v7 control games, selecting the first listed twin for each seed. Distinguish visible vs hidden checking pieces on the defender view, immediate loss, and the surviving-attacker next view. Validate every private coverage lower bound against the real post-move geometry. An attacking check can be seen by the attacking seat after its move, also when the immediate obstacle is initially hidden. Terminal outcomes and checking-piece visibility are grades only.'))


def guaranteed_attacks(view, white, action):
    """A ray must reach its target even with every hidden square occupied."""
    move = chess.Move.from_uci(action)
    pieces = list(view)
    origin, dest = move.from_square, move.to_square
    mover = pieces[origin]
    assert mover.isalpha() and mover.isupper()==white
    is_ep = mover.lower()=='p' and origin%8!=dest%8 and pieces[dest]=='-'
    quiet = pieces[dest]=='-' and not is_ep and not move.promotion
    pieces[origin]='-'
    pieces[dest]=chess.Piece(move.promotion,white).symbol() if move.promotion else mover
    if is_ep:
        pieces[dest+(-8 if white else 8)]='-'
    if mover.lower()=='k' and abs(origin-dest)==2:
        rook_square=origin+(3 if dest>origin else -4)
        rook=pieces[rook_square]
        assert rook==('R' if white else 'r')
        pieces[rook_square]='-'
        pieces[(dest+origin)//2]=rook
    occupied = sum(1<<s for s,p in enumerate(pieces) if p!='-')
    # Squares of concealed potential kings are occupied under this hypothetical.
    # Move generation for our existing pieces needs only the blocker mask.
    mask = 0
    for s,symbol in enumerate(pieces):
        if not symbol.isalpha() or symbol.isupper()!=white:
            continue
        kind = symbol.lower()
        if kind=='p':
            mask |= chess.BB_PAWN_ATTACKS[white][s]
        elif kind=='n':
            mask |= chess.BB_KNIGHT_ATTACKS[s]
        elif kind=='k':
            mask |= chess.BB_KING_ATTACKS[s]
        else:
            if kind in 'bq':
                mask |= chess.BB_DIAG_ATTACKS[s][occupied & chess.BB_DIAG_MASKS[s]]
            if kind in 'rq':
                mask |= chess.BB_RANK_ATTACKS[s][occupied & chess.BB_RANK_MASKS[s]]
                mask |= chess.BB_FILE_ATTACKS[s][occupied & chess.BB_FILE_MASKS[s]]
    return mask, quiet


def choose(private, white, actions):
    possible, _ = list(king_destinations.location_history(private, not white))[-1]
    covered = []
    quiet = []
    for action in actions:
        mask, ordinary = guaranteed_attacks(private[-1],white,action)
        covered.append(sorted(s for s in possible if mask & (1<<s)))
        quiet.append(ordinary)
    return dict(possible=sorted(possible),covered=covered,quiet=quiet,
                choice=int(all(quiet) and len(covered[1])>len(covered[0])))


def seal():
    rows = []
    for name in PANELS:
        for i,c in enumerate(roster(name)):
            frames=c['prefix']
            assert frames[-1]['ply']==c['ply']
            side=c['side']
            actions=[c['native'],c['expert']]
            assert actions[0]!=actions[1]
            result=choose([f[side] for f in frames],side=='white',actions)
            rows.append(dict(panel=name,index=i,side=side,actions=actions,**result))
    archive.write(OUT/'choices.json',rows)


def replay_outcome(frames):
    board=referee.FowBoard()
    counts=Counter([referee.position_key(board)])
    for f in frames[1:]:
        board.push(board.parse_uci(f['move']))
        counts[referee.position_key(board)]+=1
    return referee.outcome(board,counts)


def evaluate():
    rows=[]
    for selected in read(OUT/'choices.json'):
        name,i=selected['panel'],selected['index']
        folder=ROOT/'results'/PANELS[name][0]/'forks'/str(i)
        case=roster(name)[i]
        seat=case['side']
        ply=case['ply']
        white=seat=='white'
        symbol='k' if white else 'K'
        receipt=read(folder/'receipt.json')
        assert receipt['side']==seat and receipt['id']==case['id']
        prefix=case['prefix']
        opening=' '.join(f['move'] for f in prefix[1:5])
        for j,seed in enumerate(case['futureSeeds']):
            pair=read(folder/f'pair-{j}.json')
            assert pair['seed']==seed
            arms=[]
            for a,tag in enumerate(('native','expert')):
                game=read(folder/f'r{j}-{tag}.json.gz')
                frames=game['frames']
                assert frames[ply+1]['move']==selected['actions'][a]
                assert all(all(f[k]==g[k] for k in ('ply','board','white','black','move'))
                           for f,g in zip(prefix,frames[:ply+1],strict=True))
                o=game['outcome']
                assert o==pair['arms'][tag]['outcome']==receipt['pairs'][j][tag]
                assert not o['failedSide'] and tuple(replay_outcome(frames))==(o['result'],o['reason'])
                king_square=prefix[-1]['board'].index(symbol)
                assert king_square in selected['possible']
                sight=symbol in frames[ply+1][seat]
                assert king_square not in selected['covered'][a] or sight
                points=.5 if o['result']=='1/2-1/2' else float((o['result']=='1-0')==white)
                arms.append(dict(sighting=sight,points=points,
                    early=points==1. and o['reason']=='King capturable' and len(frames)==ply+3))
            assert pair['arms']['native']['postDecisionClocks']==pair['arms']['expert']['postDecisionClocks']
            rows.append(dict(panel=name,index=i,side=seat,opening=opening,stream=j,
                             choice=selected['choice'],arms=arms))
    archive.write(OUT/'ledger.json',rows)
    def summary(sub):
        gain=[r['arms'][r['choice']]['points']-r['arms'][0]['points'] for r in sub]
        measures={key:[sum(r['arms'][r['choice'] if changed else 0][key] for r in sub)
                       for changed in (False,True)] for key in ('points','sighting','early')}
        return dict(origins=len(sub)//2,continuations=len(sub),switches=sum(r['choice'] for r in sub)//2,
                    saves=sum(g>0 for g in gain),costs=sum(g<0 for g in gain),**measures)
    base=summary(rows)
    by_panel=defaultdict(lambda:defaultdict(list))
    for r in rows:
        by_panel[r['panel']][r['opening']].append(r['arms'][r['choice']]['points']-r['arms'][0]['points'])
    rng=random.Random(read(PLAN)['seed'])
    boot=[]
    for _ in range(10000):
        sampled=[x for groups in by_panel.values()
                 for cluster in rng.choices(list(groups.values()),k=len(groups)) for x in cluster]
        boot.append(mean(sampled))
    boot.sort()
    return dict(**base,byPanel={s:summary([r for r in rows if r['panel']==s]) for s in PANELS},
                byColor={s:summary([r for r in rows if r['side']==s]) for s in ('white','black')},
                clusters=sum(map(len,by_panel.values())),paired95=[boot[249],boot[9749]],
                qualifies=(base['switches']>=8 and base['sighting'][1]-base['sighting'][0]>=2
                           and (base['points'][1]-base['points'][0])/len(rows)>=.05 and boot[249]>0))


def census():
    prior=read(ROOT/'benchmarks/plans/local-v7-mixed-commit-2026-11-27-v1.json')
    counts=defaultdict(Counter)
    games=defaultdict(set)
    example=None
    for block in prior['assignments']:
        path=ROOT/block['paths'][0]
        replay=path/'replay.json.gz'
        spec=path/'spec.json'
        for file in (replay,spec):
            assert archive.digest(file)==prior['pins'][str(file.relative_to(ROOT))]
        frames=read(replay)['frames']
        skip=len(read(spec)['opening'])
        b=referee.FowBoard()
        for ply,after in enumerate(frames[1:],1):
            before=frames[ply-1]
            white=b.turn
            seat='white' if white else 'black'
            rival='black' if white else 'white'
            king=b.king(not white)
            mask,_=guaranteed_attacks(before[seat],white,after['move'])
            b.push(b.parse_uci(after['move']))
            checking=b.attackers_mask(white,king)
            assert not (mask & (1<<king)) or checking
            if ply<=skip or ply+1>=len(frames) or not checking:
                continue
            assert after[seat][king]==('k' if white else 'K')
            visible=any(after[rival][s]!='?' for s in chess.scan_forward(checking))
            group='visible' if visible else 'hidden'
            reply=frames[ply+1]
            b.push(b.parse_uci(reply['move']))
            lost=b.is_attacked_by(white,b.king(not white))
            stayed=b.king(not white)==king
            b.pop()
            if lost:
                assert ply+1==len(frames)-1
            counts[group].update(checks=1,immediateWins=lost,kingStayed=stayed,
                                 escapedByKingMove=not lost and not stayed,escapedWithoutKingMove=not lost and stayed,
                                 rankableBefore=bool(mask & (1<<king)),initiallyHidden=before[seat][king]=='?')
            games[group].add(path.name)
            if lost and not visible and example is None:
                example=dict(game=path.name,ply=ply,action=after['move'],reply=reply['move'],
                             king=chess.square_name(king),checkers=[chess.square_name(s) for s in chess.scan_forward(checking)])
    return dict(games=len(prior['assignments']),groups={k:dict(**v,games=len(games[k])) for k,v in counts.items()},
                example=example)


def run():
    p=read(PLAN)
    assert all(archive.digest(ROOT/k)==v for k,v in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        seal()
        fork=evaluate()
        historical=census()
        archive.write(OUT/'result.json',dict(forks=fork,census=historical,plan=archive.digest(PLAN),
                                            choices=archive.digest(OUT/'choices.json')))
        print(fork,historical,flush=True)
    except BaseException as exc:
        archive.write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
    else:
        raise SystemExit('use register or no arguments')
