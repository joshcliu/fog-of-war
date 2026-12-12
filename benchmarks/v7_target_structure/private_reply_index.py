"""Reuse timed v7 replies when a different move leaves the defender the same history."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, digest, referee, write


ID = 'local-v7-transferred-private-replies-2026-11-27-v1'
PLANS = ROOT / 'benchmarks/plans'
NAMES = ('sketch5-v8-white-sighting-rc2-2026-11-24-v1',
         'sketch5-v8-sighting-refinement-rc3-2026-11-25-v1',
         'sketch5-v8-sighting-both-seats-2026-11-25-v2')
SIDES = ('white', 'black')


def register():
    release = digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    files = {}
    cohorts = []
    used = set()
    for name in NAMES:
        folder = ROOT/'results'/name
        protocol = folder/'protocol.json'
        assert json.loads(protocol.read_bytes())['release'] == release
        files[str(protocol.relative_to(ROOT))] = digest(protocol)
        cases = []
        for path in sorted((folder/'direct').glob('direct-v7-*-v7-white/spec.json')):
            spec = json.loads(path.read_bytes())
            if spec['opening']:
                continue
            assert spec['arm'] == spec['opponent'] == 'v7'
            seeds = {spec['whiteSeed'], spec['blackSeed']}
            assert not seeds & used
            used.update(seeds)
            replay = path.with_name('replay.json.gz')
            for f in (replay,path):
                files[str(f.relative_to(ROOT))] = digest(f)
            cases.append(dict(seed=spec['seed'],source=str(replay.relative_to(ROOT))))
        assert len(cases) == 50
        cohorts.append(cases)
    for f in (Path(__file__).resolve(),ROOT/'vendor/mit-starter/referee.py',ROOT/'benchmarks/v7_alias_attack/local_check.py'):
        files[str(f.relative_to(ROOT))] = digest(f)
    write(PLANS/(ID+'.json'),dict(id=ID,release=release,output='results/'+ID,train=cohorts[0]+cohorts[1],
          evaluate=cohorts[2],pins=files,turns=8,priorCount=4,bootstrapSeed=3409227761,
          question='Using a different unobserved action can lead to the same defending v7 private history. Can replies actually played by timed v7 on those histories help on an independent archive, including previously unplayed candidate moves?',
          design='Use the natural-start v7-v7 games from three timed Linux cohorts. Select one replay per paired seat seed, 50 per cohort. Train on the first two and hold out the third. Use both player perspectives through their eighth decisions. The forecaster receives only their own complete sight and action history and a proposed legal action. Retain all historical training paths consistent with this input before the candidate action. Apply the action in each possible training world and look up real defender replies by the resulting full defender sight and action history. Terminal worlds have no defender reply. Average over surviving training occurrences, retaining multiplicity. A ply-frequency prior restricted to hypothetical legal replies regularizes each lookup with four pseudo-observations. Direct lookup counts real replies previously seen after the same focal history and candidate action, with the same amount of smoothing. All arms share the same fallback and 2% probability floor. No clocks or game outcomes are model features. The archived referee and defender truth from the test games never enter the forecaster. Seal predictions to disk before extracting the reply labels.',
          gate='Primary own turns 2–8, both seats, mean log-loss gain over both the board-and-ply baseline and the direct lookup of at least 0.08 nats with strictly positive game-seed paired 95% lower bounds. Additionally require at least 30 previously unplayed focal actions with transferable defender evidence in at least ten different test games, and a positive point estimate on those queries versus the direct lookup. Print reach, exact menu failures and per-turn coverage with all denominators. Turn one descriptive only. No online games or checkpoint claims from this diagnostic.',
          resources='Read-only offline replay analysis on the Mac, one low-priority process. Both full-game cohorts keep their original compute ownership. No engine workers, builds, new matches, or timing estimates.'))


def advance(key, view, own_last):
    return hashlib.sha256(key + (own_last or '-').encode('ascii') + b'|' + view.encode('ascii')).digest()


def init_key(side, view):
    return advance(side.encode(), view, None)


def read_game(case):
    with gzip.open(ROOT/case['source'],'rt') as stream:
        game = json.load(stream)
    assert game['white'] == game['black'] == 'v7'
    assert game['timeControl'] == {'baseSeconds':180,'incrementSeconds':2}
    return game['frames']


@lru_cache(maxsize=12000)
def state(prefix):
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    for text in prefix:
        board.push(board.parse_uci(text))
        counts[referee.position_key(board)] += 1
    return board, counts


@lru_cache(maxsize=20000)
def reply_input(prefix, action):
    source, counts = state(prefix)
    board = source.copy(stack=False)
    board.push(board.parse_uci(action))
    history = counts.copy()
    history[referee.position_key(board)] += 1
    if referee.outcome(board, history):
        return None
    legal = tuple(sorted(m.uci() for m in referee.fow_moves(board)))
    return referee.observation(board, board.turn), legal


@dataclass
class Index:
    compatible: dict
    responses: dict
    direct: dict
    marginal: dict

    @classmethod
    def build(cls, plan):
        data = cls(*(defaultdict(Counter) for _ in range(4)))
        for case in plan['train']:
            frames = read_game(case)
            keys = [init_key(s,frames[0][s]) for s in SIDES]
            prefix = ()
            for ply in range(min(2*plan['turns']+1,len(frames)-1)):
                side = ply%2
                next_frame = frames[ply+1]
                action = next_frame['move']
                data.compatible[keys[side]][prefix,keys[1-side]] += 1
                data.responses[keys[side]][action] += 1
                data.marginal[ply][action] += 1
                if ply+2 < len(frames):
                    data.direct[keys[side],action][frames[ply+2]['move']] += 1
                for j,seat in enumerate(SIDES):
                    keys[j] = advance(keys[j],next_frame[seat],action if j==side else None)
                prefix += (action,)
        return data


def normalized(counts):
    total = sum(counts.values())
    return {m:n/total for m,n in counts.items()} if total else {}


def smooth(counts, baseline, strength):
    return normalized(Counter(counts) + Counter({m:v*strength for m,v in baseline.items()}))


def predict(index, key, ply, action, strength):
    marginal = index.marginal[ply+1]
    exposed = index.direct.get((key,action), {})
    routed = Counter()
    common = Counter()
    matched = 0
    live = 0
    for (prefix, prior_defender_key), n in index.compatible.get(key,{}).items():
        event = reply_input(prefix,action)
        if event is None:
            continue
        view, legal = event
        fallback = normalized({m:marginal[m]+.1 for m in legal})
        hist = index.responses.get(advance(prior_defender_key,view,None),{})
        if any(m not in legal for m in hist):
            raise ValueError('same defending sight/history produced inconsistent reply menu')
        conditional = smooth(hist,fallback,strength)
        for m in legal:
            common[m] += n*fallback[m]
            routed[m] += n*conditional[m]
        live += n
        matched += n*bool(hist)
    baseline = normalized(common) or normalized(marginal)
    conditional = normalized(routed) or baseline
    direct = smooth(exposed,baseline,strength)
    return dict(base=baseline,direct=direct,transferred=conditional,live=live,matched=matched,directCount=sum(exposed.values()))


def public_to_actor(frames, side, ply):
    seat = SIDES[side]
    own = [frames[j+1]['move'] if j%2==side else None for j in range(ply)]
    return [f[seat] for f in frames[:ply+1]],own,frames[ply+1]['move']


def actor_key(side, views, own):
    key = init_key(SIDES[side],views[0])
    for view,action in zip(views[1:],own,strict=True):
        key = advance(key,view,action)
    return key


def seal(plan,out):
    index = Index.build(plan)
    rows = []
    for case in plan['evaluate']:
        data = read_game(case)
        for ply in range(min(2*plan['turns'],len(data)-2)):
            side = ply%2
            views,own,action = public_to_actor(data,side,ply)
            # Simulate deleting every field the challenger cannot have when pricing this move.
            cropped = [{SIDES[side]:f[SIDES[side]]} for f in data[:ply+1]] + [{}]
            for j in range(side,ply+1,2):
                cropped[j+1]['move'] = data[j+1]['move']
            assert public_to_actor(cropped,side,ply) == (views,own,action)
            row = predict(index,actor_key(side,views,own),ply,action,plan['priorCount'])
            rows.append(dict(seed=case['seed'],ply=ply,action=action,**row))
    write(out/'predictions.json',rows)


def metrics(rows,seed):
    if not rows:
        return dict(queries=0,games=0)
    by_game = defaultdict(list)
    for row in rows:
        by_game[row['seed']].append(row)
    summary = dict(queries=len(rows),games=len(by_game),supported=sum(r['live']>0 for r in rows),
                   seenDefender=sum(r['matched']>0 for r in rows),directSeen=sum(r['directCount']>0 for r in rows))
    for arm in ('base','direct','transferred'):
        summary[arm] = dict(nll=statistics.mean(r[arm] for r in rows),correct=sum(r[arm+'Hit'] for r in rows))
    for arm in ('base','direct'):
        groups = [(sum(r[arm]-r['transferred'] for r in v),len(v)) for v in by_game.values()]
        rng = random.Random(seed)
        estimates = []
        for _ in range(4000):
            group = rng.choices(groups,k=len(groups))
            estimates.append(sum(x for x,_ in group)/sum(n for _,n in group))
        estimates.sort()
        summary['vs'+arm] = dict(gain=summary[arm]['nll']-summary['transferred']['nll'],
                                 paired95=[estimates[99],estimates[3899]])
    return summary


def grade(plan,out):
    predictions = json.loads((out/'predictions.json').read_bytes())
    labels = {}
    for case in plan['evaluate']:
        frames = read_game(case)
        for ply in range(min(2*plan['turns'],len(frames)-2)):
            labels[case['seed'],ply] = frames[ply+2]['move']
    assert len(labels)==len(predictions)
    rows = []
    for forecast in predictions:
        actual = labels.pop((forecast['seed'],forecast['ply']))
        row = {k:v for k,v in forecast.items() if k not in ('base','direct','transferred')}
        for arm in ('base','direct','transferred'):
            dist = forecast[arm]
            assert abs(1-sum(dist.values()))<1e-8
            row[arm] = -math.log(.98*dist.get(actual,0.)+.02/4208)
            row[arm+'Hit'] = min(dist,key=lambda m:(-dist[m],m))==actual
        rows.append(row|{'actual':actual})
    primary = [r for r in rows if r['ply']>=2]
    unseen = [r for r in primary if r['matched'] and not r['directCount']]
    both = metrics(primary,plan['bootstrapSeed'])
    novel = metrics(unseen,plan['bootstrapSeed'])
    qualifies = all(both['vs'+a]['gain']>=.08 and both['vs'+a]['paired95'][0]>0 for a in ('base','direct'))
    qualifies = qualifies and len(unseen)>=30 and novel['games']>=10 and novel['vsdirect']['gain']>0
    by_turn = {t:metrics([r for r in rows if r['ply']//2+1==t],plan['bootstrapSeed']) for t in range(1,9)}
    write(out/'result.json',dict(primary=both,newActions=novel,turns=by_turn,qualifies=qualifies,
                                 sealedPredictions=digest(out/'predictions.json'),cases=rows))


if __name__ == '__main__':
    if sys.argv[1:] == ['register']:
        register()
    else:
        plan = json.loads((PLANS/(ID+'.json')).read_bytes())
        assert all(digest(ROOT/path)==sha for path,sha in plan['pins'].items())
        out = ROOT/plan['output']
        out.mkdir(exist_ok=False)
        seal(plan,out)
        grade(plan,out)
