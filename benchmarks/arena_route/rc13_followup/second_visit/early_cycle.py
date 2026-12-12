"""Validate a four-ply hypothetical-path model for draws before an exact return."""
from collections import Counter, defaultdict, deque
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'outcome_choice'))
from study import GAME_REASONS, opening, public_group, referee

chess = referee.chess
PCS = (1, 3, 3, 5, 9)
BASE = 6


def features(game):
    board = referee.FowBoard()
    frames = game['frames']
    history = deque([referee.position_key(board)], maxlen=5)
    moves = deque(maxlen=4)
    counts = Counter(history)
    out = []
    last = len(frames) - 1
    draw = game['reason'] == 'Threefold repetition'
    for ply, f in enumerate(frames[1:], 1):
        m = chess.Move.from_uci(f['move'])
        if f['ply'] != ply or not board.is_pseudo_legal(m):
            raise ValueError(('illegal replay', game['id'], ply))
        rights = int(board.clean_castling_rights())
        irreversible = board.piece_type_at(m.from_square) == chess.PAWN or board.is_capture(m)
        board.push(m)
        key = referee.position_key(board)
        counts[key] += 1
        if counts[key] >= 3 and ply < last:
            raise ValueError(('continued after threefold', game['id'], ply))
        if irreversible or key[2] != rights:
            moves.clear()
        else:
            moves.append(m)
        history.append(key)
        if ply < 20 or ply == last or len(moves) < 4 or history.count(key) > 1:
            continue
        # Both positions and the four transitions belong to a single sampled world.
        piece_masks = (board.pawns, board.knights, board.bishops, board.rooks, board.queens)
        by_side = [sum((mask & board.occupied_co[side]).bit_count() * value
                       for mask, value in zip(piece_masks, PCS)) for side in (False, True)]
        past = frames[ply-4]['board']
        current = f['board']
        if len(past) != 64 or len(current) != 64:
            raise ValueError(('invalid piece placement', game['id'], ply))
        changed = sum(a != b for a,b in zip(past, current))
        a, b, c, d = moves
        same = [a.to_square == c.from_square, b.to_square == d.from_square]
        back = [same[0] and c.to_square == a.from_square, same[1] and d.to_square == b.from_square]
        x = [ply, board.halfmove_clock, sum(by_side), abs(by_side[0]-by_side[1]),
             board.pawns.bit_count(), board.queens.bit_count(), sum(same), sum(back), changed, int(back[1])]
        out.append((x, int(draw and last-ply <= 8), not (draw and last-ply <= 4)))
    ending = referee.outcome(board, counts)
    if ending != (game['result'], game['reason']) and not (ending is None and game['reason'] == 'Move limit reached'):
        raise ValueError(('unreproduced result', game['id'], ending, game['reason']))
    return out


def collect(public, archives):
    with gzip.open(public, 'rt') as stream:
        train_families = {opening(g) for g in map(json.loads, stream) if public_group(g)[0] == 'train'}
    rows, exclusions = [], defaultdict(Counter)
    used = set()
    def add(game, panel, unit, ident):
        if ident in used:
            raise ValueError(('duplicate game', ident))
        used.add(ident)
        if panel == 'unused' or game['reason'] not in GAME_REASONS:
            exclusions[panel]['ineligible'] += 1
            return
        if panel != 'train' and opening(game) in train_families:
            exclusions[panel]['training opening'] += 1
            return
        sample = features(game)
        if not sample:
            exclusions[panel]['no qualifying path'] += 1
        for x,y,early in sample:
            rows.append((x,y,early,1/len(sample),panel,unit,ident))
    with gzip.open(public,'rt') as stream:
        for g in map(json.loads,stream):
            panel, unit = public_group(g)
            add(g,panel,unit,'public/'+g['id'])
    for archive in archives:
        with tarfile.open(archive) as tar:
            for obj in tar:
                f = Path(obj.name)
                if not obj.isfile() or not f.name.startswith('A3-') or not f.name.endswith('.json.gz'):
                    continue
                op = f.parts[0].split('-')[-1] if len(f.parts)>1 else 'v10'
                panel = 'A3-'+op
                _, pair, side = f.name.split('.')[0].split('-')
                g = json.loads(gzip.decompress(tar.extractfile(obj).read()))
                if g[side] != 'A3':
                    raise ValueError(('wrong candidate',obj.name))
                add(g,panel,panel+'/'+pair,panel+'/'+f.name)
    return rows,exclusions


def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-45,45)))


def fit(x,y,w):
    beta=np.zeros(x.shape[1]); ridge=np.eye(len(beta)); ridge[0,0]=0
    beta[0]=np.log(np.average(y,weights=w)/(1-np.average(y,weights=w)))
    for _ in range(80):
        p=sigmoid(x@beta)
        gradient=x.T@(w*(p-y))+ridge@beta
        hessian=x.T@((w*p*(1-p))[:,None]*x)+ridge
        step=np.linalg.solve(hessian,gradient)
        beta-=step
        if max(abs(step))<1e-8:
            return beta
    raise ValueError('fit did not converge')


def evaluate(rows):
    x,y,early,w,panel,unit,game=map(np.asarray,zip(*rows))
    train=panel=='train'
    mean=np.average(x[train],axis=0,weights=w[train])
    sd=np.sqrt(np.average((x[train]-mean)**2,axis=0,weights=w[train]))
    sd[sd==0]=1.
    x=np.column_stack((np.ones(len(y)),(x-mean)/sd))
    predictions=[]; fitted=[]
    for n in [BASE+1,x.shape[1]]:
        beta=fit(x[train,:n],y[train],w[train]);fitted.append(beta.tolist())
        predictions.append(sigmoid(x[:,:n]@beta))
    pp=np.column_stack(predictions)
    brier=(pp-y[:,None])**2
    ll=-np.log(np.where(y[:,None],pp,1-pp).clip(1e-12))
    def stats(mask):
        groups,ii=np.unique(unit[mask],return_inverse=True)
        weight=w[mask]
        mass=np.bincount(ii,weights=weight)
        gains=np.bincount(ii,weights=weight*(brier[mask,0]-brier[mask,1]))
        rng=np.random.default_rng(241108)
        idx=rng.integers(len(groups),size=(5000,len(groups)))
        return dict(games=len(set(game[mask])),positiveGames=len(set(game[mask&(y==1)])),
                    rows=int(mask.sum()),positives=int(y[mask].sum()),units=len(groups),
                    brier=np.average(brier[mask],axis=0,weights=weight).tolist(),
                    logLoss=np.average(ll[mask],axis=0,weights=weight).tolist(),
                    brierGain95=np.quantile(gains[idx].sum(axis=1)/mass[idx].sum(axis=1),[.025,.975]).tolist())
    panels={k:stats(panel==k) for k in sorted(set(panel))}
    panels['A3-v10 early']=stats((panel=='A3-v10') & early)
    v=panels['A3-v10']
    gates=dict(training=panels['train']['positives']>=200 and panels['train']['positiveGames']>=20,
               targetGames=v['positiveGames']>=20, targetLog=v['logLoss'][1]<v['logLoss'][0],
               targetBrier=v['brier'][1]<=.95*v['brier'][0] and v['brierGain95'][0]>0,
               transfer=all(panels[k]['brier'][1]<panels[k]['brier'][0] for k in
                            ['A3-v10 early','A3-v9','A3-v8','Greek Gift','public validation']))
    return dict(passed=all(gates.values()),gates=gates,panels=panels,mean=mean.tolist(),sd=sd.tolist(),beta=fitted)


if __name__=='__main__':
    public, archive1, archive2, dest=map(Path,sys.argv[1:])
    rows,exclusions=collect(public,[archive1,archive2])
    report=evaluate(rows)
    report['excluded']=exclusions
    inputs=[public,archive1,archive2,Path(__file__),Path(__file__).with_name('early-cycle-protocol.json'),
            Path(__file__).resolve().parents[1]/'outcome_choice/study.py']
    report['sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}
    with dest.open('x') as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write('\n')
    print(report['gates'],report['panels']['A3-v10'])
