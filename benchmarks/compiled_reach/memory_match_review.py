"""Review the memory-limited RC4 screen from the original match artifacts."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.compiled_reach.fast_material_matches import activation
from benchmarks.compiled_reach.memory_game_audit import audit
from benchmarks.compiled_reach.native_policy_matches import summarize
from benchmarks.leaf_learning.closed_review import final_decision
from benchmarks.submission_composition.study import read, sha


def distribution(rows):
    if rows:
        return dict(n=len(rows), median=median(rows), maximum=max(rows))


def workload(rows):
    searched = [r for r in rows if r['iterations']]
    full = [r for r in searched if len(r['roots']) == 128]
    memory = [r['memoryGrowth'] for r in rows if (r.get('memoryGrowth') or {}).get('enabled')]
    return dict(decisions=len(rows), sources=Counter(r['source'] for r in rows),
                searchDecisions=len(searched), zeroWorlds=sum(r['currentWorlds'] == 0 for r in rows),
                nodes=distribution([r['treeNodes'] for r in searched]),
                passes=distribution([r['iterations'] for r in searched]),
                at128Roots=dict(passes=distribution([r['iterations'] for r in full]),
                                nodes=distribution([r['treeNodes'] for r in full])),
                over8192=sum(r['treeNodes'] > 8192 for r in searched),
                overParentCap=sum(r['treeNodes'] >= 262144 for r in searched),
                growthFreezes=sum(r['growthFrozen'] for r in memory),
                sampledPeakRSS=distribution([r['sampledPeakRssBytes'] for r in memory]),
                sampleSeconds=distribution([r['sampleSeconds'] for r in memory]),
                memoryStops=Counter(r['stopReason'] for r in memory))


def review(plan_path, output):
    plan = read(plan_path)
    directory = ROOT / plan['output']
    assert read(directory / 'protocol.json') == plan
    remote = read(directory / 'review.json')
    assert remote['archive'] == sha(ROOT / plan['candidateArchive'])
    roster = read(directory / 'roster.json')['bots']
    groups = defaultdict(list)
    colors = Counter()
    games, endings, pins = [], [], {}
    for game in plan['games']:
        folder = directory / game['arm'] / game['id'] / 'game'
        summary, replay = read(folder/'summary.json'), read(folder/'replay.json')
        assert all(summary[k] == v for k,v in game.items())
        streams = []
        for role, arm in [('candidate','memory'), ('opponent','release' if game['opponent']=='frozen' else 'parent')]:
            rows = [json.loads(line) for line in (folder / (role+'.jsonl')).read_text().splitlines()]
            assert read(folder/(role+'.launch.json'))['candidate'] == plan['labels'][arm]
            activation(rows, arm)
            streams.append(rows)
            if game['stage'] == 'population':
                groups[game['opponent']+'/'+arm].extend(rows)
        audit(replay, streams, summary, [roster['candidate'],roster[game['opponent']]], plan['clocks'][game['stage']])
        assert read(folder/'audit.json')['passed'] and read(folder.parent/'execution.json')['returncode'] == 0
        for f in (folder/'summary.json', folder/'replay.json', folder/'candidate.jsonl', folder/'opponent.jsonl'):
            pins[str(f.relative_to(ROOT))] = sha(f)
        games.append(summary)
        if game['stage'] == 'population':
            colors[game['opponent']+'/'+game['color']] += summary['score']
            if summary['reason'] == 'King capturable':
                lost = int(summary['score'] == 1)
                color = game['color']
                if lost:
                    color = 'white' if color == 'black' else 'black'
                last = streams[lost][-1]
                detail = final_decision(dict(game, color=color), replay['frames'], last)
                detail.update(loser='opponent' if lost else 'candidate', opponent=game['opponent'],
                              nodes=last['treeNodes'], passes=last['iterations'])
                endings.append(detail)
    scores = summarize(games)
    assert scores['cells'] == remote['cells'] and remote['failures'] == 0 and remote['games'] == len(games)
    report = dict(games=len(games), scores=scores, pointsByColor=colors, workload={k:workload(v) for k,v in groups.items()},
                  endings=endings, inputs=pins)
    with output.open('x') as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    with compute_slot('closed memory match review'):
        review(Path(sys.argv[1]),Path(sys.argv[2]))
