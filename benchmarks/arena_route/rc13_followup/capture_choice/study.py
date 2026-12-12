"""Test same-target alternatives selected solely from the mover's observation."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import tarfile

import chess
import chess.engine
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import referee

VALUE = dict(p=1, n=3, b=3, r=5, q=9, k=0)
GROUP_SIZE = {'A3-v10': 200, 'A3-v9': 100, 'A3-v8': 100, 'RC7-v10': 179, 'RC7-v9': 70, 'RC7-v8': 96}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def eligible_kind(kind, played_value, sq):
    return kind != 'k' and VALUE[kind] < played_value and not (kind == 'p' and chess.square_rank(sq) in (0, 7))


def alternatives(view, move, color):
    """Unknown squares block rays. A capture in this test always has a visible victim."""
    origin, dest = view[move.from_square], view[move.to_square]
    if origin.lower() not in ('r', 'q') or dest.lower() not in 'pnbrq' or dest.isupper() == color:
        return None
    known = chess.BaseBoard(None)
    blockers = chess.BB_EMPTY
    for sq, c in enumerate(view):
        if c == '?':
            blockers |= chess.BB_SQUARES[sq]
        elif c != '-':
            known.set_piece_at(sq, chess.Piece.from_symbol(c))
    value = VALUE[origin.lower()]
    attackers = known.attackers_mask(color, move.to_square, known.occupied | blockers)
    return {chess.Move(sq, move.to_square) for sq in chess.scan_forward(attackers)
            if eligible_kind(view[sq].lower(), value, move.to_square)}


def material(placement, side):
    return sum(VALUE[c.lower()] * (1 if c.isupper() == side else -1) for c in placement if c != '-')


def evaluate(engine, board, actions, key):
    side = board.turn
    values, lost, safe = {}, {}, []
    for m in actions:
        board.push(m)
        lost[m] = board.is_attacked_by(not side, board.king(side))
        board.pop()
        if lost[m]:
            values[m] = -1.
        else:
            safe.append(m)
    if safe:
        full = chess.Board(board.fen(en_passant='fen'))
        if any(m not in full.legal_moves for m in safe):
            return None, lost
        info = engine.analyse(full, chess.engine.Limit(depth=6), root_moves=safe, multipv=len(safe), game=key)
        for line in info:
            if line.get('depth') != 6 or not line.get('pv'):
                continue
            m = line['pv'][0]
            if m not in safe or m in values:
                raise ValueError(('Engine root move mismatch', key, m))
            cp = line['score'].pov(side).score(mate_score=100000)
            values[m] = math.tanh(cp / 600.)
    return values if len(values) == 2 else None, lost


def inspect(game, ident, group, pair, candidate_color, engine):
    board = referee.FowBoard()
    frames = game['frames']
    score = .5 if game['result'] == '1/2-1/2' else float((game['result'] == '1-0') == candidate_color)
    landmarks = {}
    for ply in (20, 40, 60, 80, 100):
        if ply >= len(frames)-1:
            landmarks[ply] = 'already over'
        else:
            val = material(frames[ply]['board'], candidate_color)
            landmarks[ply] = 'ahead' if val >= 3 else 'behind' if val <= -3 else 'within 2'
    cases = []
    for ply, frame in enumerate(frames[1:]):
        side = board.turn
        pre = frames[ply]
        move = chess.Move.from_uci(frame['move'])
        if pre['ply'] != ply or not board.is_pseudo_legal(move):
            raise ValueError(('Illegal replay prefix', ident, ply, move))
        view = pre['white' if side else 'black']
        options = alternatives(view, move, side)
        if options is not None:
            if view != referee.observation(board, side):
                raise ValueError(('View mismatch', ident, ply))
            played_value = VALUE[view[move.from_square].lower()]
            actual = {m for m in referee.fow_moves(board)
                      if m.to_square == move.to_square and m.promotion is None and board.is_capture(m)
                      and eligible_kind(board.piece_at(m.from_square).symbol().lower(), played_value, m.to_square)}
            if options != actual:
                raise ValueError(('Private capture set differs', ident, ply))
        if options:
            cheapest = min(VALUE[view[m.from_square].lower()] for m in options)
            chosen = [m for m in options if VALUE[view[m.from_square].lower()] == cheapest]
            if len(chosen) == 1:
                alt = chosen[0]
                key = (ident, ply)
                values, lost = evaluate(engine, board, (move, alt), key)
                recapture = ply+2 < len(frames) and frames[ply+2]['move'][2:4] == chess.square_name(move.to_square)
                cases.append(dict(id=ident, pair=pair, group=group, role='candidate' if side==candidate_color else 'opponent',
                    ply=ply, played=move.uci(), alternative=alt.uci(), piece=view[move.from_square], victim=view[move.to_square],
                    values=[values[move],values[alt]] if values else None, kingLost=[lost[move],lost[alt]],
                    recaptured=recapture, netAfterRecapture=VALUE[view[move.to_square].lower()]-played_value if recapture else None,
                    fourPlyMaterialChange=material(frames[ply+4]['board'],side)-material(pre['board'],side) if ply+4<len(frames) else None))
        board.push(move)
    if frames[-1]['board'] != ''.join(board.piece_at(i).symbol() if board.piece_at(i) else '-' for i in range(64)):
        raise ValueError(('Final board mismatch', ident))
    return dict(id=ident, pair=pair, group=group, candidatePoints=score, landmarks=landmarks), cases


def summarize(all_games, rows, role, rng):
    games = {g['id']:g for g in all_games}
    affected = {r['id'] for r in rows}
    scored = [r for r in rows if r['values'] is not None]
    per_pair = {p:[0.,0] for p in sorted({g['pair'] for g in all_games})}
    for r in scored:
        data = per_pair[r['pair']]
        data[0] += r['values'][1]-r['values'][0]
        data[1] += 1
    blocks = np.array(list(per_pair.values()))
    boot = blocks[rng.integers(0,len(blocks),size=(5000,len(blocks)))].sum(axis=1)
    boot = boot[boot[:,1]>0]
    points = sum(games[k]['candidatePoints'] if role=='candidate' else 1-games[k]['candidatePoints'] for k in affected)
    material_changes = [r['fourPlyMaterialChange'] for r in rows if r['fourPlyMaterialChange'] is not None]
    return dict(games=len(games), decisions=len(rows), gradeable=len(scored), affectedGames=len(affected),
                originalPointsInAffectedGames=points, possiblePointGainCeiling=len(affected)-points,
                meanValueGain=blocks[:,0].sum()/max(1,len(scored)),
                paired95=np.quantile(boot[:,0]/boot[:,1],[.025,.975]).tolist() if len(boot) else None,
                kingLosses=[sum(r['kingLost'][i] for r in rows) for i in (0,1)],
                improvedOnePawn=sum(r['values'][1]-r['values'][0]>.165 for r in scored),
                worsenedOnePawn=sum(r['values'][0]-r['values'][1]>.165 for r in scored),
                playedImmediatelyRecaptured=sum(r['recaptured'] for r in rows),
                lostAtLeastThreeOnImmediateExchange=sum(r['recaptured'] and r['netAfterRecapture']<=-3 for r in rows),
                fourPlyMaterial=dict(available=len(material_changes),mean=np.mean(material_changes) if material_changes else None))


def run(engine_path, archives):
    games, rows, seen = [], [], set()
    engine = chess.engine.SimpleEngine.popen_uci(str(engine_path.resolve()), timeout=30)
    try:
        engine.configure({'Threads':1,'Hash':16})
        for path in archives:
            with tarfile.open(path) as archive:
                for member in archive:
                    if not member.isfile() or not member.name.endswith('.json.gz'):
                        continue
                    parts = Path(member.name).parts
                    source = parts[0] if len(parts)>1 else 'attack-confirm-v10'
                    if not source.startswith(('attack-confirm-', 'v11rc7-confirm-')):
                        continue
                    cohort = 'A3' if source.startswith('attack-') else 'RC7'
                    group = cohort+'-'+source.rsplit('-',1)[-1]
                    slot = parts[-1].split('.')[0]
                    ident = group+'/'+slot
                    if ident in seen:
                        raise ValueError(('Duplicate game',ident))
                    seen.add(ident)
                    _, pair, side = slot.split('-')
                    raw = json.loads(gzip.decompress(archive.extractfile(member).read()))
                    g, events = inspect(raw,ident,group,int(pair),side=='white',engine)
                    games.append(g)
                    rows.extend(events)
    finally:
        engine.quit()
    if Counter(g['group'] for g in games) != GROUP_SIZE:
        raise ValueError('Incomplete cohort')
    rng=np.random.default_rng(313710)
    output, phases={},{}
    for group in GROUP_SIZE:
        gs=[g for g in games if g['group']==group]
        phases[group]={}
        for ply in gs[0]['landmarks']:
            phase=defaultdict(list)
            for g in gs: phase[g['landmarks'][ply]].append(g['candidatePoints'])
            phases[group][ply]={k:dict(games=len(v),points=sum(v),wins=v.count(1.)) for k,v in phase.items()}
        output[group]={role:summarize(gs,[r for r in rows if r['group']==group and r['role']==role],role,rng)
                       for role in ('candidate','opponent')}
    a=[output['A3-'+v]['candidate'] for v in ('v10','v9','v8')]
    old=[output['RC7-'+v]['candidate'] for v in ('v10','v9','v8')]
    advance=(a[0]['affectedGames']>=20 and all(s['gradeable']>=.95*s['decisions'] and
             s['kingLosses'][1]<=s['kingLosses'][0] and s['meanValueGain']>0 for s in a) and
             bool(a[0]['paired95'] and a[0]['paired95'][0]>0) and sum(v['gradeable']*v['meanValueGain'] for v in old)>0)
    return dict(protocol=digest(Path(__file__).with_name('protocol.json')),engine=digest(engine_path),
                archives={p.name:digest(p) for p in archives},summary=output,
                candidatePointsByMaterialAndPly=phases, advance=bool(advance),cases=rows)


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]),list(map(Path,sys.argv[2:]))),indent=2,allow_nan=False))
