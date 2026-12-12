"""Read-only summaries and deterministic replay selection; no engine execution."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'benchmarks')]
from simulate import bootstrap_pairs


def summarize(games, expected=24):
    scored = [g for g in games if g['score'] is not None]
    groups = {}
    for g in scored:
        groups.setdefault(g['seed'], []).append(g)
    complete = [g for pair in groups.values()
                if len(pair) == 2 and {x['color'] for x in pair} == {'black', 'white'} for g in pair]
    scores = [g['score'] for g in scored]
    return dict(games=len(games), expectedGames=expected, scoredGames=len(scored),
                points=sum(scores), wins=scores.count(1.), draws=scores.count(.5), losses=scores.count(0.),
                candidateForfeits=sum(bool(g['failure']) and g['failure'] == g['color'] for g in games),
                opponentForfeits=sum(bool(g['failure']) and g['failure'] != g['color'] for g in games),
                completePairs=len(complete)//2, pairedBootstrap95=bootstrap_pairs(complete),
                partial=len(games) != expected, promotion=False)


def replay_selection(games):
    """Prespecified examples, selected independently for each side of each match."""
    selected = []
    for pairing in sorted({g['pairing'] for g in games}):
        subset = [g for g in games if g['pairing'] == pairing]
        for role in ('candidate', 'opponent'):
            eligible = [g for g in subset if not g['failure'] and g['score'] in (0., 1.)]
            for category, candidates in (
                ('shortest-loss', [g for g in eligible if g['score'] == (0 if role == 'candidate' else 1)]),
                ('median-length-win', [g for g in eligible if g['score'] == (1 if role == 'candidate' else 0)]),
            ):
                if candidates:
                    candidates.sort(key=lambda g: (g['plies'], g['seed'], g['color']))
                    game = candidates[0 if category == 'shortest-loss' else (len(candidates)-1)//2]
                    selected.append(dict(bot=game[role], category=category, pairing=pairing,
                                         view=game['color'] if role == 'candidate' else
                                         ('black' if game['color'] == 'white' else 'white'), replay=game['replay']))
        selected.extend(dict(category='all-forfeits', pairing=pairing, view=g['failure'], replay=g['replay'])
                        for g in subset if g['failure'])
    return selected


def phase_stats(rows):
    def distribution(key):
        values = sorted(float(m[key]) for m in rows if isinstance(m.get(key), (float, int)))
        return None if not values else dict(count=len(values), mean=sum(values)/len(values),
            median=values[len(values)//2], p95=values[min(len(values)-1, int(.95*len(values)))], max=max(values))
    return dict(decisions=len(rows),
                # Absence of a fallback field is unknown, not zero.
                fallbackObserved=sum(bool(m.get('fallback')) for m in rows),
                fallbackFieldPresent=sum('fallback' in m for m in rows),
                timings={key: distribution(key) for key in
                         ('decisionSeconds', 'beliefSeconds', 'modelWorkSeconds', 'auxRecoverySeconds')},
                recoveryDecisions=sum(bool(m.get('auxRecoveryCommitted')) for m in rows),
                nativeSearch={key: distribution(key) for key in
                              ('rootWorlds', 'constructionSeconds', 'searchSeconds', 'iterations', 'positions')},
                mistySearchEvents=sum(e.get('kind') == 'pick_move' for m in rows
                                      for e in m.get('upstreamTelemetry', [])),
                internalModelOverrunsAbove5ms=sum(m.get('modelDeadlineOverrunSeconds', 0) > .005 for m in rows))


def evidence_report(out, games):
    metrics = {}
    recovery_cases = []
    for g in games:
        folder = out/Path(g['replay']).parent
        for role, suffix in (('candidate', '-metrics.jsonl'), ('opponent', '-opponent-metrics.jsonl')):
            path = folder/f"{g['seed']}-{g['color']}{suffix}"
            rows = [json.loads(s) for s in path.read_text().splitlines()] if path.exists() else []
            metrics.setdefault(g[role], []).extend(rows)
            recovered = False
            for turn, m in enumerate(rows):
                if recovered and (m.get('mainDepletedBeforeAuxRecovery') or m.get('depleted')):
                    recovery_cases.append(dict(bot=g[role], category='depletion-after-recovery',
                        pairing=g['pairing'], replay=g['replay'], ownTurnIndex=turn,
                        view=g['color'] if role == 'candidate' else
                             ('black' if g['color'] == 'white' else 'white')))
                    break
                recovered = recovered or bool(m.get('auxRecoveryCommitted'))
    return dict(completedGames=len(games), botTelemetry={k: phase_stats(v) for k, v in metrics.items()},
                replayReviewQueue=replay_selection(games)+recovery_cases,
                caveat='Completed-decision telemetry excludes unfinished timeout work. Scores include time losses. '
                       'Selected replays are a review queue, not completed causal analysis.')
