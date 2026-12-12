"""Test a quiet king threat against every FOW defense on a collection of worlds."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.compute_slot import compute_slot
from benchmarks.v7_target_structure import concealed_material as material, pinned_recapture_archive as archive
from benchmarks.v7_alias_attack.local_check import ROOT, digest, write

ref, chess = material.ref, material.chess
ID = 'local-v7-forcing-material-2026-11-27-v1'
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
OUT = ROOT/'results'/ID
ROSTER = archive.study.archive.PLAN


def read(p):
    return json.loads(p.read_bytes())


def register():
    roster = read(ROSTER)
    pins = {}
    for split in ('validation','test'):
        for rel in roster['splits'][split]:
            spec = ROOT/rel
            for p in (spec,spec.with_name('replay.json.gz'),spec.with_name('receipt.json'),spec.parents[2]/'protocol.json'):
                pin = digest(p)
                if p in (spec,spec.with_name('replay.json.gz')):
                    assert pin==roster['pins'][str(p.relative_to(ROOT))]
                pins[str(p.relative_to(ROOT))] = pin
    for f in (Path(__file__),Path(material.__file__),Path(archive.__file__),Path(archive.verified.__file__),
              Path(archive.study.__file__),Path(ref.__file__),Path(chess.__file__),ROSTER,
              ROOT/'dist/fogitos-v7-tactical32.zip'):
        if f.is_relative_to(ROOT): pins[str(f.relative_to(ROOT))] = digest(f)
    write(PLAN,dict(id=ID,pins=pins,chessVersion=chess.__version__,panels=roster['splits'],
        eligibility='For both seats in all 21 validation and 47 assessment v7-v7 games from the existing disjoint-opening-family roster, consider every free quiet native decision. Enumerate all legal quiet alternatives that attack the enemy king. The actual move, if it also certifies, disqualifies the origin. A certificate must have at least one king-surviving reply, thereby excluding already forced royal wins.',
        certificate='Test every legal reply, including counterchecks, blocks, castling and capture of the attacker. A reply must either lose immediately or give us a legal capture of a non-pawn piece gaining at least three net material points after deducting what was captured on the reply and the strongest immediate material countercapture or promotion anywhere. Draws or terminal losses refute the certificate. If replies give us identical observations, the same subsequent capture must work on all those replies. The implementation also accepts multiple hypothetical roots and requires a common cashout per private information set across all supplied roots. Single-board census outputs use historical truth solely for retrospective opportunity measurement.',
        gate='In 47 assessment games require previously unchosen qualifying moves on at least four different two-ply opening families and opportunities worth at least four extra terminal points even if every affected nonwinning seat converted to a win. Report natural timing and actual results. A pass earns a separate private-world decision test against the native policy, then identical-clock frozen-v7 forks before any checkpoint claim.',
        resources='Run one read-only local archive reader under the compute slot; do not change timed match allocations. Save every examined origin with a positive certificate and exact private-compatible continuation count. Stop on a replay or hash failure.'))


def material_replies(board, prior, paid):
    """Only captures that keep the game live and already pay for the strongest reply."""
    good = {}
    for capture in ref.fow_moves(board):
        if board.piece_type_at(capture.to_square) not in (chess.KNIGHT,chess.BISHOP,chess.ROOK,chess.QUEEN):
            continue
        gross = material.material_gain(board,capture)-paid
        if gross<3: continue
        key = material.push(board,capture,prior)
        try:
            if ref.outcome(board,prior) is None:
                net = gross-max(material.material_gain(board,m) for m in ref.fow_moves(board))
                if net>=3: good[capture.uci()] = net
        finally:
            material.pop(board,key,prior)
    return good


def certify(worlds, setup):
    """Worlds share the acting seat's private past. Never give that seat a separate reply per board."""
    shared = {}
    defended = ignored = 0
    for root,previous in worlds:
        board = root.copy(stack=False)
        prior = previous.copy()
        actor = board.turn
        if setup not in ref.fow_moves(board) or board.is_capture(setup) or setup.promotion:
            return None
        material.push(board,setup,prior)
        if not board.is_attacked_by(actor,board.king(not actor)) or ref.outcome(board,prior) is not None:
            return None
        own_first = ref.observation(board,actor)
        win = '1-0' if actor else '0-1'
        for reply in ref.fow_moves(board):
            paid = material.material_gain(board,reply)
            key = material.push(board,reply,prior)
            try:
                end = ref.outcome(board,prior)
                if end is not None:
                    if end[0]!=win: return None
                    ignored += 1
                    continue
                good = material_replies(board,prior,paid)
                if not good: return None
                observed = (own_first,ref.observation(board,actor))
                if observed in shared:
                    good = {m:min(v,shared[observed][m]) for m,v in good.items() if m in shared[observed]}
                    if not good: return None
                shared[observed] = good
                defended += 1
            finally:
                material.pop(board,key,prior)
    if not shared: return None
    choices = {s:max(v,key=lambda m:(v[m],m)) for s,v in shared.items()}
    return dict(defenses=defended,kingLosing=ignored,observationClasses=len(shared),
                netFloor=min(shared[s][m] for s,m in choices.items()),policy=choices)


def checks(board):
    actor = board.turn
    for m in ref.fow_moves(board):
        if board.is_capture(m) or m.promotion: continue
        board.push(m)
        checking = board.is_attacked_by(actor,board.king(not actor))
        board.pop()
        if checking: yield m


def inspect(path,split):
    (spec,frames), receipt = archive.load_panel(path,split)
    with gzip.open(path.with_name('replay.json.gz'),'rt') as stream: game=json.load(stream)
    board = ref.FowBoard()
    prior = Counter([ref.position_key(board)])
    hits = []
    considered = native_hits = choices = 0
    for ply,frame in enumerate(frames[1:],1):
        native = board.parse_uci(frame['move'])
        if ply>len(spec['opening']) and not native.promotion and not board.is_capture(native):
            considered += 1
            options = list(checks(board))
            if native in options and certify([(board,prior)],native):
                native_hits += 1
            else:
                for m in options:
                    if m==native: continue
                    choices += 1
                    evidence = certify([(board,prior)],m)
                    if evidence:
                        hits.append(dict(ply=ply,side='white' if board.turn else 'black',native=native.uci(),
                                         setup=m.uci(),**{k:v for k,v in evidence.items() if k!='policy'}))
        material.push(board,native,prior)
    if not game.get('failedSide'):
        assert ref.outcome(board,prior)==(game['result'],game['reason'])
    return dict(id=spec['id'],family=spec['opening'][:2],result=game['result'],hits=hits,choices=choices,
                eligible=considered,nativeCertified=native_hits,failedSide=game.get('failedSide'),commands=receipt)


def summarize(rows):
    benefit = 0.
    families = set()
    affected = 0
    for r in rows:
        sides = {h['side'] for h in r['hits']}
        for side in sides:
            pts = .5 if r['result']=='1/2-1/2' else float(r['result']==('1-0' if side=='white' else '0-1'))
            benefit += 1-pts
        if sides:
            affected += 1
            families.add(tuple(r['family']))
    return dict(games=len(rows),origins=sum(r['eligible'] for r in rows),checksTested=sum(r['choices'] for r in rows),
                nativeCertified=sum(r['nativeCertified'] for r in rows),gamesWithAlternatives=affected,
                affectedFamilies=len(families),extraPointsIfAllConverted=benefit,
                forfeits=sum(r['failedSide'] is not None for r in rows),passes=len(families)>=4 and benefit>=4)


def fixtures():
    # Nc7 threatens the king on e8 and the rook on a8. A king step must yield the rook.
    b = ref.FowBoard('r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1')
    world = (b,Counter([ref.position_key(b)]))
    move = b.parse_uci('b5c7')
    good = certify([world],move)
    assert good and good['netFloor']==5 and good['defenses']>0 and good['kingLosing']>0
    assert all(m=='c7a8' for m in good['policy'].values())
    # White cannot see a second rook on h7. That rook can take the knight on c7.
    b2 = ref.FowBoard('r3k3/7r/8/1N6/8/8/8/4K3 w - - 0 1')
    assert ref.observation(b,chess.WHITE)==ref.observation(b2,chess.WHITE)
    second = (b2,Counter([ref.position_key(b2)]))
    assert certify([second],move) is None and certify([world,second],move) is None
    assert len(world[1])==1 and not b.move_stack
    return dict(positiveFloor=good['netFloor'],commonPlan=list(set(good['policy'].values())),
                refutingDefense='h7c7',multiworldReject=True)


def run():
    p=read(PLAN)
    assert all(digest(ROOT/k)==v for k,v in p['pins'].items()) and p['chessVersion']==chess.__version__
    OUT.mkdir()
    try:
        write(OUT/'contracts.json',fixtures())
        result = {}
        for split in ('validation','test'):
            rows = []
            for rel in p['panels'][split]:
                r=inspect(ROOT/rel,split)
                rows.append(r)
                write(OUT/(r['id']+'.json'),r)
            result[split]=summarize(rows)
            print(split,result[split],flush=True)
        write(OUT/'result.json',dict(protocol=digest(PLAN),panels=result))
    except BaseException as exc:
        write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']: register()
    elif sys.argv[1:]==['contracts']: print(fixtures())
    elif not sys.argv[1:]:
        with compute_slot(ID): run()
    else: raise SystemExit('use register, contracts or no arguments')
