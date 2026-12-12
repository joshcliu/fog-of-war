"""Fixed-model ranking of archived roots; no new search or model selection."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import signal
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import numpy as np
import torch
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import export_private, facts_from_private
from benchmarks.inventory_learning.spatial_data import make_model, modes
from benchmarks.joint_belief.fit import setup
from benchmarks.submission_analysis.root_prior_interface import placement
from research.selfplay.joint_belief import Constraints
from research.selfplay.inventory_decoder import InventoryConstraints
from research.resolve_prior import build_prior


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, indent=2, allow_nan=False); f.write('\n')


def private_replay(replay, side):
    result = deepcopy(replay)
    for key in ('result', 'reason', 'id', 'whitePlayerId', 'blackPlayerId'):
        result[key] = 'hidden'
    for ply, frame in enumerate(result['frames']):
        frame['board'] = frame['black' if side == 'white' else 'white'] = 'hidden'
        frame['clocks'] = [-1, -1]
        if ply and (((ply-1) % 2 == 0) != (side == 'white')):
            frame['move'] = 'hidden'
    return result


def independent_weights(keys, scores, fraction):
    counts = Counter(keys)
    maximum = max(scores.values())
    exp = {k: math.exp(v-maximum) for k, v in scores.items()}
    total = math.fsum(exp.values())
    return np.asarray([fraction/len(keys)+(1-fraction)*exp[k]/total/counts[k] for k in keys])


@torch.no_grad()
def inspect(folder, models, plan, arrays, sequence):
    summary, replay = read(folder/'summary.json'), read(folder/'replay.json')
    assert read(folder/'audit.json')['passed'] and summary['failure'] is None
    side = summary['color']; actor = side == 'white'
    private = export_private(private_replay(replay, side), side)
    check = export_private(replay, side)
    assert all(np.array_equal(private[k], check[k]) for k in private)
    features = torch.tensor(private['features'], dtype=torch.float32)
    encodings = {name: model.sequence(features[:, None]) for name, (model, arm) in models.items()}
    facts = facts_from_private(private, side)
    rows = [json.loads(line) for line in (folder/'candidate.jsonl').read_text().splitlines()]
    assert [r['ply'] for r in rows] == private['decisions'].tolist()
    records = []
    for row, fact in zip(rows, facts):
        ply = row['ply']; roots = row['roots']
        record = dict(ply=ply, roots=len(roots), scores={}, privateEndpoint=True)
        if not roots:
            records.append(record); continue
        boards = [referee.FowBoard(fen) for fen in roots]
        assert all(b.turn == actor and referee.observation(b, actor) == replay['frames'][ply][side] for b in boards)
        tokens = np.stack([placement(b, actor) for b in boards])
        keys = [t.astype(np.uint8).tobytes() for t in tokens]
        distinct = list(dict.fromkeys(keys))
        unique = torch.tensor(np.stack([np.frombuffer(k, dtype=np.uint8).astype(np.int64) for k in distinct]))
        n = len(unique); f = features[ply:ply+1].expand(n, -1, -1, -1)
        constraints = {'raw': Constraints.from_private(f, [fact.enemy_total]*n),
                       'budget': InventoryConstraints(f, [fact]*n)}
        record['distinctPlacements'] = n
        record['rawKey'] = key = str(sequence[0]); sequence[0] += 1
        arrays[key+'-tokens'] = tokens.astype(np.uint8)
        zero = {k: 0. for k in distinct}
        weights = {'uniform': np.full(len(roots), 1/len(roots)),
                   'structure': independent_weights(keys, zero, plan['uniformFraction'])}
        for name, (model, arm) in models.items():
            h, z = encodings[name]
            logp = model.log_prob(h[ply].expand(n, -1), z[ply].expand(n, -1, -1), unique,
                                 constraints[arm], use_budget=arm=='budget').numpy().astype(np.float64)
            assert np.isfinite(logp).all()
            score = dict(zip(distinct, logp.tolist()))
            endpoint = f'{summary["id"]}:{ply}'
            prior = build_prior(roots, keys, score, endpoint=endpoint, scored_endpoint=endpoint,
                                uniform_fraction=plan['uniformFraction'])
            alpha = np.asarray(prior.for_roots(roots, endpoint))
            assert np.max(np.abs(alpha-independent_weights(keys, score, plan['uniformFraction']))) < 1e-12
            weights[name] = alpha
            arrays[key+'-'+name+'-logp'] = np.asarray([score[k] for k in keys])
        for name, alpha in weights.items():
            arrays[key+'-'+name+'-weights'] = alpha
        records.append(record)
    # All private predictions are fixed before any referee labels are opened.
    board = referee.FowBoard(); lookup = {r['ply']: r for r in records}
    for frame in replay['frames']:
        ply = frame['ply']
        if ply: board.push_uci(frame['move'])
        assert frame['white'] == referee.observation(board, True) and frame['black'] == referee.observation(board, False)
        if ply not in lookup or not lookup[ply]['roots']: continue
        record = lookup[ply]; key = record['rawKey']
        target = placement(board, actor)
        tokens = arrays[key+'-tokens']; hidden = ~private['features'][ply,12].reshape(64)
        matching = (tokens == target).all(1)
        record['actualPlacementPresent'] = bool(matching.any())
        record['eligible'] = bool(ply >= plan['minimumPly'] and hidden.any() and record['distinctPlacements'] > 1)
        arrays[key+'-target'] = target.astype(np.uint8)
        arrays[key+'-hidden'] = hidden
        for name in ('uniform', 'structure', *models):
            alpha = arrays[key+'-'+name+'-weights']
            marginal = (alpha[:,None,None]*(tokens[:,:,None] == np.arange(7)[None,None])).sum(0)
            error = ((marginal-np.eye(7)[target])**2).sum(-1)
            occupied = hidden & (target>0)
            record['scores'][name] = dict(
                hiddenBrier=float(error[hidden].mean()) if hidden.any() else None,
                occupiedBrier=float(error[occupied].mean()) if occupied.any() else None,
                presentPlacementNll=float(-math.log(alpha[matching].sum())) if matching.any() else None,
                actualPlacementMass=float(alpha[matching].sum()))
    return dict(id=summary['id'], opponent=summary['opponent'], seed=summary['seed'],
                side=side, score=summary['score'], group=f'{summary["opponent"]}:{summary["seed"]}', decisions=records)


def summarize(games, names, seed):
    result = {}
    for field in ('hiddenBrier', 'occupiedBrier', 'presentPlacementNll'):
        groups = {}
        contexts = 0
        for g in games:
            selected = [r for r in g['decisions'] if r.get('eligible') and r['scores']['uniform'][field] is not None]
            if not selected: continue
            contexts += len(selected)
            groups.setdefault(g['group'], []).append({name: float(np.mean([r['scores'][name][field] for r in selected])) for name in names})
        means = {name: np.array([np.mean([r[name] for r in rows]) for key,rows in sorted(groups.items())]) for name in names}
        rng = np.random.default_rng(seed)
        draws = rng.integers(0, len(groups), (10000, len(groups)))
        values = {name: dict(mean=float(v.mean())) for name,v in means.items()}
        for name in names:
            if name in ('uniform', 'structure'): continue
            for baseline in ('uniform', 'structure'):
                delta = means[baseline]-means[name]
                ci = np.quantile(delta[draws].mean(1), [.025,.975]).tolist()
                values[name]['gainVs'+baseline] = dict(mean=float(delta.mean()), paired95=ci)
        result[field] = dict(contexts=contexts, groups=len(groups), values=values)
    return result


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args(); plan = read(args.plan)
    out = ROOT/plan['output']; out.mkdir(exist_ok=False); start=time.monotonic()
    def timeout(*_): raise TimeoutError('Root likelihood diagnostic wall limit')
    signal.signal(signal.SIGALRM, timeout); signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items(): assert sha(ROOT/name)==digest,name
            setup(); models={}
            for row in plan['models']:
                payload=torch.load(ROOT/row['checkpoint'],map_location='cpu',weights_only=True)
                assert (payload['arm'],payload['seed'],payload['epoch']) == (row['arm'],row['seed'],24)
                assert payload['modes'] == modes(row['arm'])
                model=make_model(row['arm']).eval(); model.load_state_dict(payload['state'],strict=True)
                models[row['name']]=(model,row['arm'])
            save(out/'protocol.json',plan)
            arrays={}; sequence=[0]; games=[]
            for folder in plan['gameFolders']:
                games.append(inspect(ROOT/folder,models,plan,arrays,sequence))
                (out/'progress.json').write_text(json.dumps(dict(games=len(games),seconds=time.monotonic()-start)))
            with (out/'predictions.npz').open('xb') as f: np.savez_compressed(f,**arrays)
            save(out/'games.json',games)
            metrics=summarize(games,('uniform','structure',*models),plan['bootstrapSeed'])
            for name,digest in plan['hashes'].items(): assert sha(ROOT/name)==digest,name
            rows=[r for g in games for r in g['decisions']]
            result=dict(passedExecution=True,checkedAt=datetime.now(timezone.utc).isoformat(),
                seconds=time.monotonic()-start,games=len(games),decisions=len(rows),
                rootEntries=sum(r['roots'] for r in rows),emptyRootDecisions=sum(not r['roots'] for r in rows),
                actualPlacementPresent=sum(r.get('actualPlacementPresent',False) for r in rows),metrics=metrics,
                sourcePins=len(plan['hashes']), privateRedactionPassed=True, truthOnlyPosthoc=True,
                conditionalNllSelectionBias=True, priorWeightsIndependentlyChecked=True,
                descriptiveOnly=True, modelGateChanged=False, candidateSelected=False,
                strengthEvidence=False, newSearch=False, botIntegrated=False,
                predictionsSha256=sha(out/'predictions.npz'), gamesSha256=sha(out/'games.json'))
            save(out/'review.json',result); print(json.dumps(result,indent=2))
    except BaseException as exc:
        save(out/'failure.json',dict(error=repr(exc),traceback=traceback.format_exc(),seconds=time.monotonic()-start)); raise
    finally: signal.alarm(0)


if __name__=='__main__': main()
