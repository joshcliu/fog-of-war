"""Join historical hidden king-capture opportunities to the actual defender's search."""
from collections import Counter
import gzip
import json

from benchmarks.v7_alias_attack.local_check import ROOT, digest, write


def read_gzip(path):
    with gzip.open(path, 'rt') as handle:
        return json.load(handle)


def run():
    archive = ROOT / 'results/local-v7-observation-equivalent-attacks-2026-11-27-v1/recorded-defenses.json'
    study = json.loads(archive.read_bytes())
    totals = Counter()
    cases = []
    pins = {str(archive.relative_to(ROOT)): digest(archive)}
    for game in study['games']:
        folder = ROOT / 'results' / study['source'] / 'match' / game['id']
        defender = 'black' if game['seat'] == 'white' else 'white'
        offset = int(defender == 'black')
        log = folder / (defender + '.jsonl.gz')
        spec = folder / 'spec.json'
        replay = folder / 'replay.json.gz'
        assert digest(replay) == game['sha256']
        for source in (log, spec, replay):
            pins[str(source.relative_to(ROOT))] = digest(source)
        g = read_gzip(replay)
        start = len(json.loads(spec.read_bytes())['opening'])
        with gzip.open(log, 'rt') as handle:
            rows = {r['decision']: r for r in map(json.loads, handle)}
        hits = {h['ply']: h for h in game['hits']}
        eligible = 0
        for ply in range(1, len(g['frames']) - 1):
            if ply <= start or ply % 2 != offset:
                continue
            if ply + 2 == len(g['frames']) and g['reason'] == 'King capturable':
                continue
            eligible += 1
            reply = g['frames'][ply + 1]['move']
            row = rows.get(ply // 2 + 1, {})
            if row:
                assert row['move'] == reply
            searched = row.get('decisionSource') == 'search'
            closed = (searched and row['positions'] > row['rootWorlds'] and
                      row['carriedWorlds'] - row['offPathWorlds'] >= 32 and row['freshWorlds'] == 0)
            totals['eligible'] += 1
            totals['searched'] += searched
            totals['closed'] += closed
            if ply in hits:
                assert hits[ply]['defense'] == reply
                cases.append(dict(game=game['id'], **hits[ply], defender=defender, searched=searched,
                                  closed=closed, roots=row.get('rootWorlds'), positions=row.get('positions'),
                                  fresh=row.get('freshWorlds'), bank=row.get('bank')))
        assert eligible == game['evaluatedDecisions'], (game['id'], eligible, game['evaluatedDecisions'])
    assert len(cases) == study['summary']['hindsightOpportunities']
    write(ROOT/'results/local-v7-hidden-attack-response-roots-2026-11-27.json',
          dict(pins=pins, sample=totals, hindsightCases=cases))


if __name__ == '__main__':
    run()
