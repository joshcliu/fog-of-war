"""Small, game-weighted logistic leaf models with a locked whole-game test set.

Requires NumPy only. Fit never reads test rows. Evaluate never refits models.
The target is historical expected points, not an equilibrium/counterfactual value.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

FEATURES = ['sf_logit', 'tempo', 'material', 'pawn_advance', 'king_escapes',
            'king_ring_pressure', 'king_attacked', 'stage_sf', 'stage_tempo',
            'visibility', 'enemy_king_seen', 'hidden_material', 'hidden_majors',
            'hidden_king_ring_pressure']
# Current king visibility is exactly the king-attacked feature under FoW rules.
# Keep its wire-schema slot, but exclude it from fitting to avoid halving the
# ridge penalty relative to the nonfog control along that duplicated direction.
MODELS = {'sf_calibrated': [0], 'nonfog': list(range(9)),
          'fog': [i for i in range(14) if i != 10]}
RIDGES = [.001, .01, .1]
BLEND = .15


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path, expected):
    data = json.loads(path.read_text())
    if data['features'] != FEATURES or not data['rows']:
        raise ValueError('Wrong or empty dataset')
    if any(row['split'] != expected for row in data['rows']):
        raise ValueError('Refusing incorrect partition for ' + expected)
    # Older frozen extraction tables used a state-only terminal probe. A final
    # threefold-repetition row can survive that probe; exclude by replay history.
    data['historyTerminalRowsExcluded'] = sum(r['remainingPlies'] == 0 for r in data['rows'])
    data['rows'] = [r for r in data['rows'] if r['remainingPlies'] > 0]
    if not data['rows']:
        raise ValueError('No nonterminal rows')
    return data


def arrays(rows):
    x = np.asarray([r['features'] for r in rows], dtype=np.float64)
    y = np.asarray([r['label'] for r in rows], dtype=np.float64)
    counts = Counter(r['game'] for r in rows)
    w = np.asarray([1. / counts[r['game']] for r in rows]);w /= w.sum()
    return x, y, w


def sigmoid(z):
    return 1. / (1. + np.exp(-np.clip(z, -40., 40.)))


def fit_model(rows, indices, ridge):
    x, y, weight = arrays(rows);x = x[:, indices]
    prior = np.zeros(len(indices));prior[indices.index(0)] = 1.
    beta = prior.copy()

    def objective(b):
        z = x @ b
        return np.sum(weight * (np.logaddexp(0., z) - y * z)) + .5 * ridge * np.sum((b - prior) ** 2)

    iterations = 0
    for iterations in range(60):
        prob = sigmoid(x @ beta)
        grad = x.T @ (weight * (prob - y)) + ridge * (beta - prior)
        hess = x.T @ ((weight * prob * (1. - prob))[:, None] * x) + ridge * np.eye(len(indices))
        step = np.linalg.solve(hess, grad)
        if np.max(np.abs(step)) < 1e-9:
            break
        scale = 1.;old = objective(beta)
        while scale > 1e-8 and objective(beta - scale * step) > old:
            scale *= .5
        beta -= scale * step
    full = np.zeros(len(FEATURES));full[indices] = beta
    if not np.isfinite(full).all() or max(abs(full)) > 100.:
        raise ValueError('Invalid fitted coefficients')
    return full, iterations + 1


def losses(rows, pred):
    _, y, _ = arrays(rows);p = np.clip(pred, 1e-6, 1. - 1e-6)
    return -(y * np.log(p) + (1. - y) * np.log1p(-p))


def scores(rows, pred):
    _, y, w = arrays(rows)
    point_error = (pred - y) ** 2
    decisive = y != .5
    accuracy = float(np.sum(w[decisive] * ((pred[decisive] >= .5) == (y[decisive] == 1.))) / np.sum(w[decisive])) if decisive.any() else None
    calibration = []
    for lo in np.linspace(0., .8, 5):
        mask = (pred >= lo) & (pred < lo + .2 + (1e-12 if lo == .8 else 0.))
        if mask.any():
            calibration.append({'lower': float(lo), 'rows': int(mask.sum()),
                                'weight': float(w[mask].sum()),
                                'prediction': float(np.average(pred[mask], weights=w[mask])),
                                'score': float(np.average(y[mask], weights=w[mask]))})
    return {'rows': len(rows), 'games': len(set(r['game'] for r in rows)),
            'groups': len(set(r['group'] for r in rows)),
            'logLoss': float(np.dot(w, losses(rows, pred))),
            'pointScoreMSE': float(np.dot(w, point_error)),
            'decisiveAccuracy': accuracy, 'calibration': calibration}


def predictions(rows, coefficients):
    x, _, _ = arrays(rows)
    result = {'sf_raw': np.asarray([(1. + r['sf']) / 2. for r in rows])}
    for name, weights in coefficients.items():
        result[name] = sigmoid(x @ np.asarray(weights))
        result[name + '_blend15'] = (1. - BLEND) * result['sf_raw'] + BLEND * result[name]
    return result


def cluster_difference(rows, left_pred, right_pred, repetitions=4000):
    # Positive difference favors right. Average rows within games, then resample
    # whole seed groups, preserving colors and related ablation games together.
    delta = losses(rows, left_pred) - losses(rows, right_pred)
    per_game, game_group = defaultdict(list), {}
    for row, value in zip(rows, delta):
        per_game[row['game']].append(float(value));game_group[row['game']] = row['group']
    groups = defaultdict(list)
    for game, values in per_game.items():
        groups[game_group[game]].append(float(np.mean(values)))
    values = list(groups.values());rng = np.random.default_rng(71325)
    totals = np.asarray([sum(v) for v in values]);counts = np.asarray([len(v) for v in values])
    selections = rng.integers(0, len(values), size=(repetitions, len(values)))
    samples = totals[selections].sum(axis=1) / counts[selections].sum(axis=1)
    return {'mean': float(totals.sum() / counts.sum()),
            'bootstrap95': [float(x) for x in np.quantile(samples, [.025, .975])],
            'groups': len(values), 'draws': repetitions}


def summarize(rows, coefficients):
    pred = predictions(rows, coefficients)
    overall = {name: scores(rows, p) for name, p in pred.items()}
    strata = {}
    masks = {'early_ply_8_20': [r['ply'] <= 20 for r in rows],
             'middle_ply_21_60': [20 < r['ply'] <= 60 for r in rows],
             'late_ply_over_60': [r['ply'] > 60 for r in rows],
             'more_than_6_plies_before_end': [r['remainingPlies'] > 6 for r in rows],
             'within_6_plies_of_end': [r['remainingPlies'] <= 6 for r in rows]}
    masks['configured_search_ceiling_at_least_1_second'] = [r.get('searchSecondsBudget') is not None and r['searchSecondsBudget'] >= 1. for r in rows]
    masks['configured_search_ceiling_at_most_0_2_second'] = [r.get('searchSecondsBudget') is not None and r['searchSecondsBudget'] <= .2 for r in rows]
    masks['normal_180plus2_clock_with_1_second_ceiling'] = [r.get('searchSecondsBudget') == 1. and r.get('baseTime') == 180. and r.get('increment') == 2. for r in rows]
    masks.update({'family_' + family: [r['family'] == family for r in rows]
                  for family in sorted(set(r['family'] for r in rows))})
    teams = Counter(team for r in rows for team in r.get('opponents', []))
    masks.update({'opponent_' + team: [team in r.get('opponents', []) for r in rows]
                  for team, count in teams.items() if count >= 100})
    for name, mask in masks.items():
        if not any(mask):
            continue
        subset = [r for r, keep in zip(rows, mask) if keep]
        strata[name] = {model: scores(subset, p[mask]) for model, p in pred.items()}
    differences = {}
    for left, right in [('sf_raw', 'fog_blend15'), ('sf_calibrated', 'fog'),
                        ('nonfog', 'fog'), ('nonfog_blend15', 'fog_blend15'),
                        ('sf_raw', 'sf_calibrated_blend15')]:
        differences[left + '_minus_' + right] = cluster_difference(rows, pred[left], pred[right])
    return {'overall': overall, 'strata': strata, 'logLossDifferences': differences}


def write_model(path, weights):
    text = 'fog-value-v1 ' + str(len(FEATURES)) + '\n'
    text += ''.join(f'{name} {weight:.17g}\n' for name, weight in zip(FEATURES, weights))
    path.write_text(text)


def fit(train_path, validation_path, output):
    if output.exists():
        raise ValueError('Refusing to overwrite locked fitted models')
    train = load(train_path, 'train');validation = load(validation_path, 'validation')
    if train['manifestSha256'] != validation['manifestSha256']:
        raise ValueError('Different frozen manifests')
    if set(r['group'] for r in train['rows']) & set(r['group'] for r in validation['rows']):
        raise ValueError('Training and validation groups overlap')
    chosen, fits = {}, {}
    vx, _, _ = arrays(validation['rows'])
    for name, indices in MODELS.items():
        trials = []
        for ridge in RIDGES:
            weights, iterations = fit_model(train['rows'], indices, ridge)
            score = scores(validation['rows'], sigmoid(vx @ weights))['logLoss']
            trials.append({'ridge': ridge, 'validationLogLoss': score,
                           'weights': weights.tolist(), 'iterations': iterations})
        best = min(trials, key=lambda r: r['validationLogLoss'])
        chosen[name] = best['weights'];fits[name] = {'selectedRidge': best['ridge'], 'trials': trials}
    report = {'version': 'fog-value-fit-v2', 'manifestSha256': train['manifestSha256'],
              'trainingCodeSha256': digest(__file__), 'numpyVersion': np.__version__,
              'pythonExecutable': sys.executable, 'pythonVersion': sys.version,
              'excludedDuplicateFeature': 'enemy_king_seen equals king_attacked; schema weight fixed at zero',
              'historyTerminalRowsExcluded': {'train': train['historyTerminalRowsExcluded'],
                                              'validation': validation['historyTerminalRowsExcluded']},
              'trainSha256': digest(train_path), 'validationSha256': digest(validation_path),
              'fixedBlend': BLEND, 'features': FEATURES, 'fits': fits, 'coefficients': chosen,
              'trainGames': len(set(r['game'] for r in train['rows'])),
              'validation': summarize(validation['rows'], chosen),
              'trainPositionKeys': sorted(set(' '.join(r['childFen'].split()[:4]) for r in train['rows'])),
              'trainGroups': sorted(set(r['group'] for r in train['rows'])),
              'validationGroups': sorted(set(r['group'] for r in validation['rows'])),
              'testSeen': False, 'deploymentApproved': False,
              'limitations': ['Actual replay states differ from sampled counterfactual search leaves.',
                              'State and current visibility features omit private histories and beliefs.',
                              'Outcome labels depend on historical players, their errors, budgets and policies.',
                              'Scalar heuristic is not a safe subgame-solving value or calibrated equilibrium value.',
                              'All training opponents are local Adaptive variants; public opponents require separate validation.']}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + '\n')
    for name, weights in chosen.items():
        write_model(output.with_suffix('.' + name + '.model'), weights)
    print(json.dumps({'output': str(output), 'sha256': digest(output),
                      'validationLogLoss': {k: v['logLoss'] for k, v in report['validation']['overall'].items()},
                      'differences': report['validation']['logLossDifferences']}, indent=2))


def evaluate(data_path, fit_path, output, ood=False):
    if output.exists():
        raise ValueError('Refusing to overwrite locked test report')
    data = load(data_path, 'test');fitted = json.loads(fit_path.read_text())
    if not ood and data['manifestSha256'] != fitted['manifestSha256']:
        raise ValueError('Test manifest differs')
    excluded = set(fitted['trainGroups']) | set(fitted['validationGroups'])
    if excluded & set(r['group'] for r in data['rows']):
        raise ValueError('Test groups overlap development groups')
    report = summarize(data['rows'], fitted['coefficients'])
    known = set(fitted['trainPositionKeys'])
    distinct = [r for r in data['rows'] if ' '.join(r['childFen'].split()[:4]) not in known]
    report['unseenBoardRows'] = len(distinct)
    report['previouslySeenBoardRows'] = len(data['rows']) - len(distinct)
    if distinct:
        report['unseenBoards'] = summarize(distinct, fitted['coefficients'])
    report.update({'fitSha256': digest(fit_path), 'dataSha256': digest(data_path),
                   'historyTerminalRowsExcluded': data['historyTerminalRowsExcluded'],
                   'manifestSha256': data['manifestSha256'], 'deploymentApproved': False,
                   'outOfDistribution': ood,
                   'dependenceCaveat': 'Arena game bootstrap does not account for repeated teams; descriptive only.' if ood else None,
                   'interpretation': 'Predictive held-out evaluation only. No playing-strength claim.'})
    metric = report['overall']
    if ood:
        report['screenGateChecks'] = {'fogBlendWithinPoint01OfRawSF':
                                     metric['fog_blend15']['logLoss'] <= metric['sf_raw']['logLoss'] + .01}
        report['screenGateMeaning'] = 'OOD deterioration veto only; local gate and runtime validation are separately required.'
    else:
        report['screenGateChecks'] = {'fogBlendImprovesRawSF': metric['fog_blend15']['logLoss'] < metric['sf_raw']['logLoss'],
                                     'fogPureWithinPoint01OfNonfog': metric['fog']['logLoss'] <= metric['nonfog']['logLoss'] + .01,
                                     'fogBlendWithinPoint01OfNonfogBlend': metric['fog_blend15']['logLoss'] <= metric['nonfog_blend15']['logLoss'] + .01}
        report['screenGateMeaning'] = 'Predeclared permissive gate for an exploratory match, not evidence of stronger play.'
    report['screenGatePass'] = all(report['screenGateChecks'].values())
    output.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'output': str(output), 'testLogLoss': {k: v['logLoss'] for k, v in report['overall'].items()},
                      'differences': report['logLossDifferences'],
                      'unseenBoardRows': len(distinct)}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode', required=True)
    f = sub.add_parser('fit');f.add_argument('--train', type=Path, required=True)
    f.add_argument('--validation', type=Path, required=True);f.add_argument('--output', type=Path, required=True)
    e = sub.add_parser('evaluate');e.add_argument('--data', type=Path, required=True)
    e.add_argument('--fit', type=Path, required=True);e.add_argument('--output', type=Path, required=True)
    e.add_argument('--ood', action='store_true', help='Evaluate an entirely separate opponent holdout without refitting')
    args = parser.parse_args()
    if args.mode == 'fit':
        fit(args.train, args.validation, args.output)
    else:
        evaluate(args.data, args.fit, args.output, args.ood)


if __name__ == '__main__':
    main()
