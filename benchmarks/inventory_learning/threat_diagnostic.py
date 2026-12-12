"""Training-only audit of attack events implied by frozen belief proposals.

Models receive only private prefixes. True placements label completed draws.
No action, policy, model weight, threshold or candidate is selected here.
"""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import resource
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
import numpy as np
import torch
from benchmarks.compute_slot import compute_slot
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.evaluate import context_indices
from benchmarks.inventory_learning.budget_evaluate import draw
from research.selfplay.spatial_belief import SpatialBelief

FIELDS = ('king', 'hiddenKing', 'major', 'hiddenMajor')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open('x') as handle:
        json.dump(value, handle, indent=2, allow_nan=False)
        handle.write('\n')


def own_board(feature):
    flat = feature.reshape(23, 64)
    board = chess.Board(None)
    for kind, square in zip(*np.nonzero(flat[:6])):
        assert board.piece_at(int(square)) is None
        board.set_piece_at(int(square), chess.Piece(int(kind)+1, chess.WHITE))
    assert board.king(chess.WHITE) is not None
    targets = sorted(s for s, p in board.piece_map().items() if p.piece_type in (4, 5, 6))
    return board, targets


def reference_attacks(feature, placements):
    """Chess attack bitboards; pinned attacks count in capture-the-king FOW."""
    base, targets = own_board(feature)
    hidden = ~feature[12].reshape(64).astype(bool)
    out = np.zeros((len(placements), len(targets), 2), dtype=bool)
    for i, tokens in enumerate(placements):
        board = base.copy(stack=False)
        for square in np.flatnonzero(tokens):
            assert board.piece_at(int(square)) is None
            board.set_piece_at(int(square), chess.Piece(int(tokens[square]), chess.BLACK))
        for j, target in enumerate(targets):
            attackers = list(board.attackers(chess.BLACK, target))
            out[i, j, 0] = bool(attackers)
            out[i, j, 1] = any(hidden[s] for s in attackers)
    return targets, out


def geometric_attacks(feature, placements):
    """Independent array/ray arithmetic; no chess attack or move generator."""
    flat = feature.reshape(23, 64)
    own = flat[:6].any(0)
    targets = np.flatnonzero(flat[[3, 4, 5]].any(0)).tolist()
    hidden = ~flat[12].astype(bool)
    occupied = (placements > 0) | own[None]
    out = np.zeros((len(placements), len(targets), 2), dtype=bool)
    for j, target in enumerate(targets):
        row, col = divmod(target, 8)
        for dx, dy, kinds in [(1, -1, (1,)), (1, 1, (1,))]:
            r, c = row+dx, col+dy
            if 0 <= r < 8 and 0 <= c < 8:
                s = 8*r+c
                hit = np.isin(placements[:, s], kinds)
                out[:, j, 0] |= hit
                out[:, j, 1] |= hit & hidden[s]
        for dx, dy in ((1,2),(1,-2),(-1,2),(-1,-2),(2,1),(2,-1),(-2,1),(-2,-1)):
            r, c = row+dx, col+dy
            if 0 <= r < 8 and 0 <= c < 8:
                s = 8*r+c
                hit = placements[:, s] == 2
                out[:, j, 0] |= hit
                out[:, j, 1] |= hit & hidden[s]
        for dx, dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            active = np.ones(len(placements), dtype=bool)
            r, c, distance = row+dx, col+dy, 1
            while 0 <= r < 8 and 0 <= c < 8:
                s = 8*r+c
                slider = (placements[:, s] == (3 if dx and dy else 4)) | (placements[:, s] == 5)
                hit = active & (slider | ((placements[:, s] == 6) & (distance == 1)))
                out[:, j, 0] |= hit
                out[:, j, 1] |= hit & hidden[s]
                active &= ~occupied[:, s]
                r += dx; c += dy; distance += 1
    return targets, out


def measures(feature, targets, predictions, actual):
    flat = feature.reshape(23, 64)
    king = np.asarray([bool(flat[5, s]) for s in targets])
    assert king.sum() == 1
    result = {}
    for name, subset, column in (('king', king, 0), ('hiddenKing', king, 1),
                                  ('major', ~king, 0), ('hiddenMajor', ~king, 1)):
        if not subset.any():
            result[name] = None
            continue
        p = predictions[:, subset, column].mean(0)
        y = actual[0, subset, column].astype(float)
        result[name] = dict(brier=float(np.mean((p-y)**2)), predicted=float(p.mean()),
                            observed=float(y.mean()), targets=int(len(y)),
                            positives=int(y.sum()), positiveZeroDraws=int(((y == 1) & (p == 0)).sum()))
    return result


def preflight(seed):
    rng = np.random.default_rng(seed)
    for _ in range(32):
        feature = np.zeros((23, 8, 8), dtype=bool)
        squares = rng.permutation(64)
        feature[5].flat[squares[0]] = True
        for i in range(1, 9):
            feature[int(rng.integers(5))].flat[squares[i]] = True
        feature[12] = rng.integers(2, size=(8,8)).astype(bool)
        tokens = np.zeros((16,64), dtype=np.int8)
        tokens[:, squares[9:29]] = rng.integers(1,7,size=(16,20))
        a, b = reference_attacks(feature,tokens), geometric_attacks(feature,tokens)
        assert a[0] == b[0] and np.array_equal(a[1],b[1])
    return dict(fixtures=32, positions=512, allAttackMapsEqual=True)


def summaries(rows, plan):
    summary = {}
    for model in plan['models']:
        selected = [r for r in rows if r['model'] == model['name']]
        metrics = {}
        for field in FIELDS:
            families = defaultdict(list)
            for r in selected:
                if r['values'][field] is not None:
                    families[r['group']].append(r['values'][field])
            metrics[field] = {k:float(np.mean([np.mean([v[k] for v in values]) for values in families.values()]))
                              for k in ('brier','predicted','observed')} if families else None
            if families:
                metrics[field].update(families=len(families),
                    positives=sum(v['positives'] for values in families.values() for v in values),
                    positiveZeroDraws=sum(v['positiveZeroDraws'] for values in families.values() for v in values))
        summary[model['name']] = dict(metrics=metrics, contexts=len(selected),
            invalidInventories=sum(r['invalidInventories'] for r in selected), draws=64*len(selected))
    return summary


def run(plan, out):
    setup()
    save(out/'preflight.json', preflight(plan['fixtureSeed']))
    models = {}
    for spec in plan['models']:
        payload = torch.load(ROOT/spec['checkpoint'], map_location='cpu', weights_only=True)
        assert (payload['arm'],payload['seed'],payload['epoch']) == (spec['arm'],spec['seed'],8)
        assert payload['modes'] == dict(attention_enabled=False,use_budget=spec['arm']=='budget')
        model = SpatialBelief(attention_enabled=False).eval()
        model.load_state_dict(payload['state'],strict=True)
        models[spec['name']] = model
    rows, arrays, ncontexts = [], {}, 0
    for game in plan['games']:
        assert game['split'] == 'fit' and game['originalSplit'] == 'train'
        for item in game['streams']:
            with np.load(ROOT/item['path'],allow_pickle=False) as raw:
                private = {k:raw[k] for k in ('features','enemy_totals','captured_counts','decisions')}
            private['side'] = item['side']
            for index in context_indices(private):
                ply = int(private['decisions'][index]); feature = private['features'][ply]
                key = str(ncontexts); ncontexts += 1
                arrays['features-'+key] = feature
                proposals = []
                # No target/mask/FEN/opponent action is present in this argument.
                for spec in plan['models']:
                    tokens, valid = draw(models[spec['name']],private,index,spec['arm'],plan['samplingSeed']+ncontexts)
                    targets, attacks = reference_attacks(feature,tokens)
                    proposals.append((spec,tokens,valid,targets,attacks))
                # Referee labels are opened only after all four proposal pools exist.
                with np.load(ROOT/item['path'],allow_pickle=False) as raw:
                    target = raw['targets'][index:index+1]
                actual_targets, actual = reference_attacks(feature,target)
                arrays['truth-'+key] = target
                for spec,tokens,valid,targets,attacks in proposals:
                    assert targets == actual_targets
                    name = spec['name']+'-'+key
                    arrays['draws-'+name] = tokens
                    arrays['attacks-'+name] = attacks
                    rows.append(dict(model=spec['name'],game=game['id'],group=game['group'],side=item['side'],
                        stream=item['path'],source=game['source'],index=index,ply=ply,key=key,arrayKey=name,
                        targets=targets,invalidInventories=int((~valid).sum()),
                        values=measures(feature,targets,attacks,actual)))
                print(f'context={ncontexts} game={game["id"]} side={item["side"]} ply={ply}',flush=True)
    save(out/'contexts.json',rows)
    with (out/'draws.npz').open('xb') as handle:np.savez_compressed(handle,**arrays)
    # Reopen the saved evidence. Independent geometry must match every proposal
    # and target, including black-to-canonical orientation of actual replay boards.
    checked = 0; replays = {}
    with np.load(out/'draws.npz',allow_pickle=False) as evidence:
        for row in json.loads((out/'contexts.json').read_text()):
            feature = evidence['features-'+row['key']]
            target = evidence['truth-'+row['key']]
            tokens = evidence['draws-'+row['arrayKey']]
            targets, attacks = geometric_attacks(feature,tokens)
            assert targets == row['targets']
            assert np.array_equal(attacks,evidence['attacks-'+row['arrayKey']])
            target_squares, actual = geometric_attacks(feature,target)
            assert target_squares == targets
            assert measures(feature,targets,attacks,actual) == row['values']
            if row['source'] not in replays:
                replays[row['source']] = json.loads((ROOT/row['source']).read_text())
            full = replays[row['source']]['frames'][row['ply']]['board']
            actual_enemy = np.zeros(64,dtype=np.int64)
            actual_own = np.zeros((6,64),dtype=bool)
            for square,char in enumerate(full):
                canonical = square if row['side']=='white' else square^56
                symbol = char if row['side']=='white' else char.swapcase()
                if symbol in 'pnbrqk':actual_enemy[canonical]='pnbrqk'.index(symbol)+1
                if symbol in 'PNBRQK':actual_own['PNBRQK'.index(symbol),canonical]=True
            assert np.array_equal(actual_enemy,target[0])
            assert np.array_equal(actual_own,feature[:6].reshape(6,64))
            checked += len(tokens)+1
    return dict(passed=True,contexts=ncontexts,proposalPools=len(rows),
        independentGeometryPositions=checked,models=summaries(rows,plan),
        drawsSha256=sha(out/'draws.npz'),trainingOnly=True,diagnosticOnly=True,
        modelSelection=False,thresholdSelection=False,playingStrengthEvidence=False,
        maxRssPlatformUnits=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text());out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    started=time.monotonic()
    def timeout(*_):raise TimeoutError('Threat diagnostic wall budget')
    signal.signal(signal.SIGALRM,timeout)
    try:
        with compute_slot(plan['id']):
            signal.alarm(plan['wallSeconds'])
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            save(out/'protocol.json',plan)
            result=run(plan,out)
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result.update(checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-started,sourcePins=len(plan['hashes']))
            save(out/'review.json',result)
            print(json.dumps(result,indent=2))
    except BaseException as exc:
        save(out/'failure.json',dict(error=repr(exc),traceback=traceback.format_exc(),seconds=time.monotonic()-started));raise


if __name__=='__main__':main()
