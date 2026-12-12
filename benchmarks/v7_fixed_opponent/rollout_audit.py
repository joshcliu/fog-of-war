"""Measure target-query sharing and independently graded rollout choices."""
from collections import Counter, defaultdict
from pathlib import Path
import random
import sys

from benchmarks.v7_fixed_opponent import reply_groups as groups
from benchmarks.v7_king_probe import study as archive

ROOT = archive.ROOT
ID = 'local-v7-sibling-rollouts-2026-11-27-v1'
OUT = ROOT/'results'/ID
PLAN = ROOT/'benchmarks/plans'/(ID+'.json')
DIRECTED = 'sketch5-v7-earned-forks-208-2026-11-23-v1'
ARMS = ('native', 'expert')
digest, read, write = archive.archive.digest, archive.read, archive.archive.write
referee = groups.referee


def panel_files():
    for panel, (name, roster) in archive.PANELS.items():
        yield panel, ROOT/'results'/name, archive.roster(panel), ROOT/roster
    run = ROOT/'results'/DIRECTED
    yield 'directed', run, read(run/'protocol.json')['cases'], run/'protocol.json'


def register():
    pins = {}
    def pin(path):
        pins[str(path.relative_to(ROOT))] = digest(path)
    for path in (Path(__file__).resolve(), Path(groups.__file__), Path(archive.__file__),
                 Path(referee.__file__), ROOT/'benchmarks/greek_gift_model/expert_choice_study.py',
                 ROOT/'benchmarks/v7_earned_forks/study.py'):
        pin(path)
    for _, run, cases, roster in panel_files():
        pin(roster)
        pin(run/'protocol.json')
        for i, case in enumerate(cases):
            folder = run/'forks'/str(i)
            pin(folder/'receipt.json')
            for j in range(len(case['futureSeeds'])):
                pin(folder/f'pair-{j}.json')
                for arm in ARMS:
                    pin(folder/f'r{j}-{arm}.json.gz')
    write(PLAN, dict(id=ID, pins=pins, bootstrap=3628070001,
        question='Can we afford to query frozen v7 over more possible moves by sharing identical defender inputs? When we simulate the actual defender, does a move that earns more points in simulation earn more on different random streams?',
        grouping='Enumerate all legal moves on each of the 74 archived origin boards. Exclude game-ending moves from the query denominator. Within each single defender prefix, bank, internal snapshot, and random stream group by exact next observation and legal reply menu. Include all origins whether either offered move belongs to a shared group. Grade agreement on actual same-seed replies to the two offered moves and compare with independent-seed agreement on the same move. Kernel useful if it avoids at least 20% of calls across all legal actions. Report exact agreement separately from call savings; normal clock makes independent executions stochastic. Do not share successors or values.',
        rollout='Use all 26 directed-search origins from 17 openings, two simulated whole games per move (first two registered streams) and grade on the last two streams only. Select alternative iff greater sum of simulated points, otherwise original. Score against always original and always alternative. Separately apply one simulation per move using stream zero and grade on stream one at the two 24-origin archives with ordinary v7 playing all tails. These are archived forks with a privileged correct parent world and defender state. Historical outcomes were public. No fitted parameters or prospective qualification.',
        gate='For the four-stream primary panel require >=5 distinct switched decisions, >=.05 gain per graded continuation and positive opening-cluster paired 95% lower limit against BOTH fixed actions. Treat each of the two other archives separately. Give all three point totals, both colors, forfeits and uncertainty. A pass warrants a prospective multi-world private study. Never use the real hidden state or an opponent private trace to price a live move. No rerolls.'))


def points(outcome, seat):
    assert not outcome['failedSide']
    if outcome['result'] == '1/2-1/2':
        return .5
    assert outcome['result'] in ('1-0', '0-1')
    return float((outcome['result']=='1-0')==(seat=='white'))


def origin(panel, run, i, case):
    folder = run/'forks'/str(i)
    receipt = read(folder/'receipt.json')
    assert (receipt['id'], receipt['side']) == (case['id'], case['side'])
    n = len(case['futureSeeds'])
    ply = case['ply']
    record = []
    prefix = None
    for j, seed in enumerate(case['futureSeeds']):
        pairing = read(folder/f'pair-{j}.json')
        assert pairing['seed']==seed
        a,b = [pairing['arms'][arm] for arm in ARMS]
        assert a['postDecisionClocks']==b['postDecisionClocks'] and a['probes']==b['probes']
        assert all((x['seq'],x['workers'])==(y['seq'],y['workers'])
                   for x,y in zip(a['snapshot'],b['snapshot'],strict=True))
        trial = []
        for arm in ARMS:
            game = read(folder/f'r{j}-{arm}.json.gz')
            f = game['frames']
            if prefix is None:
                prefix = f[:ply+1]
            assert prefix==f[:ply+1] and f[ply+1]['move']==case[arm]
            assert all(abs(x-y)<1e-5 for x,y in zip(f[ply+1]['clocks'],a['postDecisionClocks'],strict=True))
            out = game['outcome']
            assert out==pairing['arms'][arm]['outcome']==receipt['pairs'][j][arm]
            trial.append(dict(points=points(out,case['side']),
                              reply=f[ply+2]['move'] if len(f)>ply+2 else None))
        record.append(trial)
    assert len(set(case['futureSeeds']))==n
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    for f in prefix[1:]:
        board.push(board.parse_uci(f['move']))
        counts[referee.position_key(board)]+=1
    previous_counts = counts.copy()
    legal = {m.uci() for m in referee.fow_moves(board)}
    grouped, ended = groups.siblings(board, counts)
    assert counts==previous_counts and len(board.move_stack)==ply
    info = {m:k for k,moves in grouped.items() for m in moves}
    assert legal==info.keys()|ended.keys() and not info.keys()&ended.keys()
    lookup = groups.query_replies(grouped, lambda k:k.legal[0])
    assert all(lookup[m]==k.legal[0] for m,k in info.items())
    for trial in record:
        for arm, trace in zip(ARMS,trial,strict=True):
            key = case[arm]
            if key in info:
                assert trace['reply'] in info[key].legal
            else:
                assert trace['reply'] is None
    both = all(case[k] in info for k in ARMS)
    same = both and info[case['native']]==info[case['expert']]
    cut = n//2
    pick = int(sum(t[1]['points']-t[0]['points'] for t in record[:cut])>0)
    scores = {a:sum(t[k]['points'] for t in record[cut:]) for k,a in enumerate(ARMS)}
    opening = (str(case['openingSeed']) if panel=='directed'
               else ' '.join(f['move'] for f in prefix[1:5]))
    return dict(index=i, opening=opening, id=case['id'], seat=case['side'], ply=ply,
                actions=[case[k] for k in ARMS], live=len(info), queries=len(grouped),
                terminal=len(ended), modeSize=max(map(len,grouped.values()), default=0),
                equivalent=same if both else None, chosen=pick, graded=n-cut,
                scores=scores|{'simulated':scores[ARMS[pick]]}, streams=record)


def describe(rows, seed):
    bins = defaultdict(list)
    for r in rows:
        bins[r['opening']].append(r)
    def delta(items, arm):
        return (sum(x['scores']['simulated']-x['scores'][arm] for x in items)
                /sum(x['graded'] for x in items))
    rng = random.Random(seed)
    diffs = {a:[] for a in ARMS}
    for _ in range(6000):
        resampled = [r for fam in rng.choices(list(bins.values()),k=len(bins)) for r in fam]
        for a in ARMS:
            diffs[a].append(delta(resampled,a))
    intervals = {a:[sorted(ds)[149], sorted(ds)[5849]] for a,ds in diffs.items()}
    def scores(sub):
        return {a:sum(r['scores'][a] for r in sub) for a in (*ARMS,'simulated')}
    return dict(origins=len(rows), openings=len(bins), games=sum(r['graded'] for r in rows),
                switches=sum(r['chosen'] for r in rows), points=scores(rows),
                byColor={side:scores([r for r in rows if r['seat']==side]) for side in ('white','black')},
                pairedGain={a:delta(rows,a) for a in ARMS}, paired95=intervals,
                passes=sum(r['chosen'] for r in rows)>=5 and
                all(delta(rows,a)>=.05 and intervals[a][0]>0 for a in ARMS))


def run():
    protocol = read(PLAN)
    assert all(digest(ROOT/p)==h for p,h in protocol['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        all_rows = []
        for panel, path, cases, _ in panel_files():
            all_rows.extend(origin(panel,path,i,c)|{'panel':panel} for i,c in enumerate(cases))
        write(OUT/'origins.json',all_rows)
        live = sum(r['live'] for r in all_rows)
        calls = sum(r['queries'] for r in all_rows)
        same = [r for r in all_rows if r['equivalent'] is True]
        def agreement(rows):
            pairs=[t for r in rows for t in r['streams'] if all(s['reply'] for s in t)]
            return [sum(t[0]['reply']==t[1]['reply'] for t in pairs),len(pairs)]
        repeated = [(a['reply'], b['reply']) for r in all_rows for j in range(0,len(r['streams']),2)
                    for a,b in zip(r['streams'][j],r['streams'][j+1],strict=True) if a['reply'] and b['reply']]
        result = dict(protocol=digest(PLAN),origins=len(all_rows),liveActions=live,uniqueSiblingInputs=calls,
            reduction=1-calls/live,equivalentOfferedPairs=len(same),sameInputSameStream=agreement(same),
            differentInputSameStream=agreement([r for r in all_rows if r['equivalent'] is False]),
            sameMoveDifferentStream=[sum(a==b for a,b in repeated),len(repeated)],
            queryGate=1-calls/live>=.20,forfeits=0,
            studies={p:describe([r for r in all_rows if r['panel']==p],protocol['bootstrap']+j)
                     for j,p in enumerate(('directed','origin','expert'))})
        write(OUT/'result.json',result)
        print(result)
    except BaseException as error:
        write(OUT/'failure.json',dict(error=repr(error)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run()
