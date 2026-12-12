"""Descriptive decomposition of sealed historical forecasts; no new inference.

All 120 scored queries are retained with their original family/seed weights.
Capture labels use archived truth only after the original predictions were
sealed. This script never runs a model, engine, rule generator or game.
"""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'results/macos-misty-observation-prior-2026-11-03-v1'
OUTPUT = BASE/'capture-decomposition-2026-11-06.json'
BASELINES = ('distinct', 'uniform_moves')


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def own_pieces(board, white):
    return Counter(p for p in board if p in ('PNBRQK' if white else 'pnbrqk'))


def run():
    assert not OUTPUT.exists(), 'Preserve completed analysis'
    plan = read(BASE/'protocol.json')
    gate = read(BASE/'gate.json')
    scored = read(BASE/'aggregate/scored-queries.json')
    assert gate['passed'] is True and gate['mechanismPassed'] is False
    assert len(scored) == gate['scoredQueries'] == 120
    assert len(plan['cases']) == gate['completedGames'] == 40
    groups = Counter((q['family'], q['seed']) for q in scored)
    families = sorted({q['family'] for q in scored})
    family_seeds = Counter(f for f,_ in groups)
    cases = {c['id']:c for c in plan['cases']}
    hashes = {str((BASE/n).relative_to(ROOT)):sha(BASE/n)
              for n in ('protocol.json', 'gate.json', 'aggregate/scored-queries.json')}
    replays = {}
    for c in plan['cases']:
        path = ROOT/c['replay']
        replays[c['id']] = read(path)
        hashes[c['replay']] = sha(path)
        sealed = BASE/c['id']/'sealed-predictions.json'
        assert sha(sealed) == gate['sealedPredictionHashes'][c['id']]
        hashes[str(sealed.relative_to(ROOT))] = sha(sealed)
    rows = []
    for q in scored:
        c = cases[q['id']]
        assert (q['family'],q['seed'],q['color']) == (c['family'],c['sourceSeed'],c['color'])
        frames = replays[q['id']]['frames']
        ply = q['ply']
        before = frames[ply+1]
        after = frames[ply+2] if ply+2 < len(frames) else None
        removed = Counter()
        if after:
            prior = own_pieces(before['board'], q['color']=='white')
            following = own_pieces(after['board'], q['color']=='white')
            assert not (following-prior), 'Opponent turn unexpectedly added our piece'
            removed = prior-following
            assert sum(removed.values()) <= 1
        category = 'no-recorded-reply' if after is None else 'capture' if removed else 'quiet'
        weight = 1/(len(families)*family_seeds[q['family']]*groups[q['family'],q['seed']])
        gains = {base:q['scores'][base]['logLoss']-q['scores']['private_prior']['logLoss']
                 for base in BASELINES}
        rows.append(dict(id=q['id'], ply=ply, family=q['family'], seed=q['seed'],
            category=category, opponentMove=None if after is None else after['move'],
            capturedPieces=dict(removed), originalWeight=weight, parentWorlds=q['parentWorlds'],
            emptySupport=q['emptySupport'], scores=q['scores'], logLossGains=gains))

    def summarize(selected):
        weight = sum(r['originalWeight'] for r in selected)
        contribution = {b:sum(r['originalWeight']*r['logLossGains'][b] for r in selected)
                        for b in BASELINES}
        return dict(queries=len(selected), originalWeight=weight,
            weightedLogLossGainContribution=contribution,
            weightedMeanLogLossGain={b:v/weight if weight else None for b,v in contribution.items()},
            emptyQueries=sum(r['emptySupport'] for r in selected),
            queriesImproved={b:sum(r['logLossGains'][b]>1e-12 for r in selected) for b in BASELINES},
            queriesWorsened={b:sum(r['logLossGains'][b]<-1e-12 for r in selected) for b in BASELINES})

    aggregate = summarize(rows)
    assert abs(aggregate['originalWeight']-1) < 1e-12
    for b in BASELINES:
        expected = gate['overall'][b]['logLoss']-gate['overall']['private_prior']['logLoss']
        assert abs(aggregate['weightedLogLossGainContribution'][b]-expected) < 1e-12
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(), postHoc=True,
        diagnosticOnly=True, newPredictions=0, newGames=0, strengthEvidence=False,
        originalMechanismGatePassed=False, originalGateUnchanged=True,
        scriptSha256=sha(Path(__file__)), inputHashes=hashes, aggregate=aggregate,
        byReply={k:summarize([r for r in rows if r['category']==k]) for k in sorted({r['category'] for r in rows})},
        byFamilyAndReply={f+':'+k:summarize([r for r in rows if r['family']==f and r['category']==k])
            for f in families for k in sorted({r['category'] for r in rows})},
        bySupport={k:summarize([r for r in rows if (r['parentWorlds']>1)==multiple and not r['emptySupport']])
            for k,multiple in [('singleton',False),('multiple',True)]},
        rows=rows, limitations=[
            'Descriptive post hoc subgroups, not new gates or independent validation.',
            'All original family/seed/query weights retained; contributions add to the original overall log-loss improvement.',
            'Queries are correlated within games; counts of improvements are not significance tests.',
            'Capture classification uses post-decision truth only and was never available to the forecaster.',
            'Predicting a private observation is not calibrated hidden-state inference or better action selection.',
            'The original empty-support failure remains failed; no model integration is authorized by this review.'])


if __name__ == '__main__':
    result = run()
    OUTPUT.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(output=str(OUTPUT.relative_to(ROOT)), aggregate=result['aggregate'],
                         byReply=result['byReply'], byFamilyAndReply=result['byFamilyAndReply']),indent=2))
