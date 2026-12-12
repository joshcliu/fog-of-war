"""Grade the frozen short-search disagreement rule on matched historical decisions."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

ROUTE = Path(__file__).resolve().parents[2]
ROOT = ROUTE.parents[1]
sys.path[:0] = [str(ROUTE / 'decision_bench'), str(ROOT / 'vendor/mit-starter')]
import referee
import true_regret


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def indexed(rows):
    records = {r['id']: r for r in rows}
    if len(records) != len(rows):
        raise ValueError('Duplicate replay decision')
    return records


def grade(case, short, longer, references, values):
    board = referee.FowBoard(case['fen'])
    side = board.turn
    if referee.observation(board, side) != case['turns'][-1]['views'][-1]:
        raise ValueError(('Private view differs from referee', case['id']))
    legal = {m.uci() for m in referee.fow_moves(board)}
    safe = set()
    for move in legal:
        board.push_uci(move)
        if not board.is_attacked_by(not side, board.king(side)):
            safe.add(move)
        board.pop()
    if safe != set(case['safe']) or len(legal) != case['legal']:
        raise ValueError(('Move list differs from stored oracle', case['id']))
    actions = [run['choice'] for run in (short, longer)]
    if not set(actions) <= legal:
        raise ValueError(('Illegal archived choice', case['id']))
    metrics = short['metrics']
    if not (metrics['lastMove'] in legal and metrics['meanMove'] in legal):
        raise ValueError(('Invalid short-search evidence', case['id']))
    trigger = metrics['meanMove'] != metrics['lastMove']
    seconds = [r['replySeconds'] for r in (short, longer)]
    if seconds[1] <= seconds[0]:
        raise ValueError(('Nonpositive measured time difference', case['id']))
    # An unsafe action has an exact loss label, including when orthodox Stockfish omits it.
    cost = None
    if safe and safe <= values.keys():
        best = max(values[m] for m in safe)
        cost = [best - values[m] if m in safe else 2.0 for m in actions]
    elif not safe:
        cost = [2.0, 2.0]
    ref_actions = [r['choice'] for r in references if not r['error'] and r['source'] == 'search']
    agreement = [sum(m == a for a in ref_actions) / len(ref_actions) for m in actions] if ref_actions else None
    return dict(id=case['id'], color=case['color'], phase=min((len(case['turns'])-1)//10, 3),
                trigger=trigger, seconds=seconds, actions=actions, cost=cost,
                loss=[int(m not in safe) for m in actions], agreement=agreement)


def panel(rows, measure, rng):
    """Resample entire decisions within strata and refit the matched spending rates."""
    rows = [r for r in rows if r[measure] is not None]
    totals = np.zeros((5001, 5))
    for color, phase in sorted({(r['color'], r['phase']) for r in rows}):
        block = [r for r in rows if (r['color'], r['phase']) == (color, phase)]
        idx = np.vstack([np.arange(len(block)), rng.integers(len(block), size=(5000, len(block)))])
        a, b = np.asarray([r[measure] for r in block]).T
        change = np.asarray([r['seconds'][1]-r['seconds'][0] for r in block])[idx]
        trigger = np.asarray([r['trigger'] for r in block])[idx]
        delta = (b-a)[idx]
        baseline = a[idx].sum(axis=1)
        change_sum = delta.sum(axis=1)
        time_rate = (trigger*change).sum(axis=1) / change.sum(axis=1)
        totals += np.column_stack([baseline, baseline+change_sum,
                                   baseline+(trigger*delta).sum(axis=1),
                                   baseline+trigger.mean(axis=1)*change_sum,
                                   baseline+time_rate*change_sum])
    totals /= len(rows)
    diff = totals[:, 2]-totals[:, 4]
    return dict(cases=len(rows), means=dict(zip(('short','long','gated','equalRate','equalSeconds'), totals[0])),
                delta=diff[0], paired95=np.quantile(diff[1:], [.025,.975]).tolist())


def run(engine):
    evidence = ROOT / 'results/arena-route'
    source = evidence/'decision-cases-v1.jsonl.gz'
    with gzip.open(source, 'rt') as f:
        cases = indexed(list(map(json.loads, f)))
    paths = [evidence/'sketch5'/arm/'rows.jsonl' for arm in ('dec-t1','dec-t4','dec-ref-a','dec-ref-b')]
    runs = [indexed(list(map(json.loads, p.read_text().splitlines()))) for p in paths]
    if len(runs[0]) != 300 or any(r.keys() != runs[0].keys() for r in runs):
        raise ValueError('The four archived runs must cover the same 300 cases')
    selected = []
    excluded = {}
    for ident in sorted(runs[0]):
        rr = [r[ident] for r in runs]
        if len({r['seed'] for r in rr if not r['error']})>1 or any(r['turns']!=len(cases[ident]['turns']) for r in rr if not r['error']):
            raise ValueError(('Different replay inputs', ident))
        if all(not r['error'] and r['source']=='search' for r in rr[:2]):
            selected.append(ident)
        else:
            excluded[ident] = [(r.get('source'),r['error']) for r in rr[:2]]
    if len({cases[i]['arenaId'] for i in selected}) != len(selected):
        raise ValueError('Expected one decision per game')
    os.environ['DEPTH'] = '4'
    true_regret.ENGINE = str(engine)
    values = true_regret.engine_values({i:cases[i]['fen'] for i in selected})
    rows = [grade(cases[i], runs[0][i], runs[1][i], [r[i] for r in runs[2:]], values[i]) for i in selected]
    rng = np.random.default_rng(313707)
    panels = {m:panel(rows,m,rng) for m in ('cost','loss','agreement','seconds')}
    triggers = sum(r['trigger'] for r in rows)
    groups = {}
    for flag in [False,True]:
        subset = [r for r in rows if r['trigger']==flag]
        gradeable = [r for r in subset if r['cost'] is not None]
        groups[str(flag)] = dict(cases=len(subset), changed=sum(r['actions'][0]!=r['actions'][1] for r in subset),
            gradeable=len(gradeable), meanPolicyCost=np.mean([r['cost'] for r in gradeable],axis=0).tolist(),
            kingLosses=np.sum([r['loss'] for r in subset],axis=0).tolist())
    qualify = (panels['cost']['paired95'][1]<0 and triggers>=20 and panels['cost']['cases']>=.8*len(rows)
               and panels['loss']['delta']<=0)
    return dict(inputs={p.name if p==source else p.parent.name:digest(p) for p in [source,*paths]},
                protocol=digest(Path(__file__).with_name('search-disagreement-protocol.json')),
                engine=digest(engine), scheduled=300, excluded=excluded,
                ungradedCost=[r['id'] for r in rows if r['cost'] is None], groups=groups,
                measures=panels, advance=bool(qualify))


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]).resolve()), indent=2))
