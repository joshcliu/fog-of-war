"""Test the independent and joint terminal values of an early setup and its follow-up."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_line_plans.study import (ROOT, SIDES, ZIP, audit_frames, check_native,
    compute_slot, digest, fresh_openings, live, make_controller, read, replace, scorer_env, write)
from benchmarks.v7_opening_best_response.route_readout import MODES, PairPolicy

HERE = Path(__file__).resolve().parent
ID = 'local-v7-concealed-opening-factorial-2026-11-27-v1'
PLAN = ROOT / 'benchmarks/plans' / (ID + '.json')
OUT = ROOT / 'results' / ID
POLICY = HERE / 'route_readout.py'


def register():
    parent = PLAN.with_name('local-v7-natural-opening-best-response-2026-11-27-v1.json')
    old = read(parent)
    src = (ROOT / old['reader']).parent / 'sources'
    archive = ROOT / old['output'] / 'train'
    games = [archive / f'{i}-{s}' / 'game.json.gz' for i in range(64) for s in range(2)]
    files = [parent, ZIP, Path(__file__), POLICY, *games, *sorted(src.iterdir()),
             Path(live.__file__), Path(live.player.__file__), ROOT/'benchmarks/v7_line_plans/study.py',
             ROOT/'benchmarks/v7_fresh_grid/register.py', ROOT/'benchmarks/v6_live_forks/controller.py',
             ROOT/'benchmarks/overflow_fork/family.py', ROOT/'benchmarks/v6_tactical_sampler/verify_release.py',
             ROOT/'benchmarks/v6_tactical_sampler/server.py', ROOT/'benchmarks/v6_tactical_sampler/cpu_model.py',
             ROOT/'benchmarks/v6_simulated_belief/data.py', ROOT/'vendor/mit-starter/referee.py',
             ROOT/old['brain'], ROOT/old['engine'], *sorted((ROOT/old['model']).glob('*.npz'))]
    pins = {str(f.relative_to(ROOT)): digest(f) for f in files}
    assert all(pins[k] == v for k,v in old['pins'].items() if k in pins)
    starts = [o for line in fresh_openings(3917450121)[:6] for o in ([], line)]
    write(PLAN, {k:old[k] for k in ('brain','engine','model')} | dict(id=ID, pins=pins,
        source=str(src.relative_to(ROOT)), archive=str(archive.relative_to(ROOT)),
        blocks=[dict(opening=o,seed=3917450121+2048*i) for i,o in enumerate(starts)],
        arms=list(MODES), orderSeed=3918450121, bootstrapSeed=3919450121, lanes=2,
        question='Does following a concealed positional setup after the real v7 reply earn more terminal points than either intervention alone?',
        policy='On own turns 2 through 6, find the first quiet alternative with strictly better weighted child value after charging the full shortfall in native solver utility, and a higher probability of concealing the moved piece on its destination than the native move. On the next own turn apply the same positional comparison without the concealment condition. Both decisions protect native captures and promotions, sampled immediate wins and immediate king safety. Optimize each move from that turn’s own private search. Only one opportunity per game. No assumption the defender has forgotten a previously seen piece. Execute setup and follow independently in a full factorial. All arms detect the trigger even if they play native at setup. A missing private menu retains the native choice.',
        qualification='Run synthetic checks then look only at the candidate-side private menus on the fixed trajectories of the 128 previously collected four-round Mac training games. Require eligible setup and follow-up in at least eight games in each color. The observations stay as recorded, even if this policy would have changed a prior move. This checks availability only. If it fails, stop this version. Before timed games require identical fixed-work native choices, sizes, roots, refinements, expansions and strategy on four private turns in each seat with the reader enabled.',
        test='12 fresh matched seed blocks, half natural and half distinct four-ply starts. Each block includes all four arms each color against the frozen submitted v7 release-source defender. All arms pay identical early reader instrumentation. Both seats run normal timed 180+2 search. Randomize arm order and halt admissions after a forfeit or worker error. Independent games from matched starts; clocks and carried trees may diverge. Measure terminal points, by color, activation and forfeits. Bootstrap entire seed blocks for both-minus-ordinary and the interaction both-minus-setup-minus-follow-plus-ordinary. The combined arm advances to independent verification only if it earns at least 60% and beats both singles, both lower 95% bounds are positive, and it executes both changes in at least four games per seat. A passing result here is a screen.'))


def qualify(p):
    OUT.mkdir()
    a = [0., 0., 0., .25, 0., 0., 0.]
    b = [0., .25, 0., .75, 0., 0., 0.]
    menu = {'a2a3':a,'b2b3':b}
    from benchmarks.v7_opening_best_response.route_readout import alternative
    for field, val in [(0,-.4), (3,.25), (4,.1), (5,.1)]:
        weakened = b.copy()
        weakened[field] = val
        assert alternative({'a2a3':a,'b2b3':weakened}, 'a2a3', True) is None
    for field in (4, 6):
        guarded = a.copy()
        guarded[field] = 1.
        assert alternative({'a2a3':guarded,'b2b3':b},'a2a3',True) is None
    for mode in MODES:
        actor = PairPolicy(mode)
        assert actor.choose(1,'search','a2a3',menu) == ('a2a3',None)
        assert actor.choose(2,'prefix','a2a3',menu) == ('a2a3',None)
        for turn,phase in [(3,'setup'),(4,'follow')]:
            move, event = actor.choose(turn,'search','a2a3',menu)
            assert event['phase'] == phase and (move=='b2b3') == (mode in (phase,'both'))
        assert actor.choose(5,'search','a2a3',menu) == ('a2a3',None)
    counts = {}
    for side,color in enumerate(SIDES):
        coverage = []
        for i in range(64):
            file = ROOT/p['archive']/f'{i}-{side}'/'game.json.gz'
            actor = PairPolicy('both')
            events = {}
            with gzip.open(file,'rt') as f:
                rows = json.load(f)['trace']
            for row in rows:
                if row['side'] != color or row['decision'] > 7:
                    continue
                choice = row.get('choice') if row['decisionSource']=='search' else row['move']
                _,event = actor.choose(row['decision'],row['decisionSource'],choice,row.get('targetMenu'))
                if event: events[event['phase']] = event
            coverage.append(dict(index=i,events=events))
        n = sum(bool(r['events'].get('follow',{}).get('used')) for r in coverage)
        counts[color] = dict(setup=sum('setup' in r['events'] for r in coverage),both=n,games=64,rows=coverage)
    passed = all(c['both'] >= 8 for c in counts.values())
    write(OUT/'qualification.json', dict(protocol=digest(PLAN), passed=passed, colors=counts,
          decision='eligible for native parity and timed games' if passed else 'stop without games'))
    print('Private menu coverage', {s:(r['setup'],r['both']) for s,r in counts.items()}, 'passed',passed)


def player_source():
    with ZipFile(ZIP) as z:
        source = z.read('player.py').decode()
    marker = "            actual='-' if prefix"
    source = replace(source,marker,"""            if not prefix:
                choice, event = pair_policy.choose(seq, source, choice, info.pop('targetMenu', None))
                if event is not None:
                    info['pairEvent'] = event
"""+marker)
    marker = "    try:\n        print('ready',flush=True)"
    source = replace(source,marker,"    from route_readout import PairPolicy\n    pair_policy=PairPolicy(args.pair_mode)\n"+marker)
    source = replace(source,"    play(p.parse_args())","    p.add_argument('--pair-mode', choices="+repr(MODES)+", default='both')\n    os.environ['FOGITOS_TARGET_ACTOR']='1'\n    play(p.parse_args())")
    return source


def build(p):
    src = OUT/'source'
    shutil.copytree(ROOT/p['source'],src)
    brain = src/'brain.cpp'
    expr = 'if (!prefix && std::getenv("FOGITOS_TARGET_ACTOR")'
    brain.write_text(replace(brain.read_text(),expr,'if (seq>=2 && seq<=7 && !prefix && std::getenv("FOGITOS_TARGET_ACTOR")'))
    subprocess.run(['c++','-std=c++17','-O3','-pthread',brain,'-o',OUT/'brain'],check=True)
    shutil.copyfile(POLICY,OUT/POLICY.name)
    (OUT/'player.py').write_text(player_source())
    return make_controller(replace(player_source(),'from route_readout import PairPolicy',
                         'from benchmarks.v7_opening_best_response.route_readout import PairPolicy'))


def game(p,b,side,arm,actor):
    fixture = p['blocks'][b]
    dest = OUT/'games'/f'{b:02d}-{SIDES[side]}-{arm}'
    dest.mkdir()
    g = live.Game()
    with ExitStack() as scope:
        seats = []
        for i,color in enumerate(SIDES):
            brain = OUT/'brain' if i==side else ROOT/p['brain']
            args = SimpleNamespace(brain=str(brain),engine=str(ROOT/p['engine']),seed=fixture['seed']+1000000*i,
                                   rounds=0,laboratory=True,role='candidate',pair_mode=arm)
            seat = live.Seat(actor if i==side else live.CONTROL,args,color[0])
            scope.callback(seat.close)
            seats.append(seat)
        while (end:=live.end(g)) is None:
            ply = len(g.trace)
            prefix = fixture['opening']
            if ply < len(prefix):
                assert seats[g.seat].gen.send('prefix '+prefix[ply]) is None
            row,end = live.decide(g,seats)
            if end: break
            if ply < len(prefix):
                assert row['move']==prefix[ply] and row['decisionSource']=='prefix'
            if (end:=live.commit(g,row)) is not None: break
    live.log_game(dest,'game',g,end)
    points = .5 if end['result']=='1/2-1/2' else float(end['result']==('1-0','0-1')[side])
    switches = [t['pairEvent']['phase'] for t in g.trace if t.get('pairEvent',{}).get('used')]
    row = dict(block=b,side=side,arm=arm,points=points,switches=switches,end=end,replay=digest(dest/'game.json.gz'))
    write(dest/'receipt.json',row)
    if end['failedSide'] is not None: raise RuntimeError(f'{dest.name}: {end}')
    audit_frames(dict(frames=g.frames,**end),800)
    assert all(min(f['clocks'])>0 for f in g.frames)
    return row


def assess(rows,p):
    totals = {}
    scores = {}
    for mode in MODES:
        group = [r for r in rows if r['arm']==mode]
        assert len(group)==24 and len({(r['block'],r['side']) for r in group})==24
        points = [r['points'] for r in group]
        totals[mode] = dict(points=sum(points),wdl=[points.count(x) for x in (1,.5,0)],
            colors=[sum(r['points'] for r in group if r['side']==i) for i in (0,1)],
            doubleSwitch=[sum(r['switches']==['setup','follow'] for r in group if r['side']==i) for i in (0,1)])
        scores[mode] = [sum(r['points'] for r in group if r['block']==b)/2 for b in range(12)]
    paired = {}
    for label,weights in [('bothMinusOrdinary',(-1,0,0,1)),('interaction',(1,-1,-1,1))]:
        d = [sum(w*scores[m][b] for w,m in zip(weights,MODES,strict=True)) for b in range(12)]
        rng = random.Random(p['bootstrapSeed'])
        boot = sorted(sum(rng.choices(d,k=len(d)))/len(d) for _ in range(10000))
        paired[label] = dict(mean=sum(d)/len(d),interval95=[boot[249],boot[9749]])
    both = totals['both']
    passed = (both['points']>=.6*24 and all(both['points']>totals[m]['points'] for m in ('setup','follow'))
              and min(both['doubleSwitch'])>=4 and all(v['interval95'][0]>0 for v in paired.values()))
    return dict(arms=totals,paired=paired,forfeits=0,qualifies=passed)


def run(p):
    assert read(OUT/'qualification.json')['passed']
    (OUT/'games').mkdir()
    try:
        os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                          OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',FOGITOS_TARGET_ACTOR='1')
        actor = build(p)
        parity = {s:check_native(s,[(brain,ROOT/p['engine'],dict(os.environ)) for brain in
                                     (ROOT/p['brain'],OUT/'brain')]) for s in SIDES}
        write(OUT/'build.json',dict(protocol=digest(PLAN),parity=parity,
            hashes={name:digest(OUT/name) for name in ('brain','player.py',POLICY.name)}))
        rows = []
        with ThreadPoolExecutor(max_workers=p['lanes']) as pool:
            for b,fixture in enumerate(p['blocks']):
                specs = [(s,m) for s in (0,1) for m in MODES]
                random.Random(p['orderSeed']+fixture['seed']).shuffle(specs)
                for j in range(0,len(specs),p['lanes']):
                    wave = [pool.submit(game,p,b,s,m,actor) for s,m in specs[j:j+p['lanes']]]
                    rows.extend(f.result() for f in wave)
                write(OUT/'games'/f'block-{b:02d}.json',rows[-len(specs):])
                print('Completed games',len(rows),flush=True)
        write(OUT/'result.json',assess(rows,p))
    except BaseException as exc:
        write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    else:
        p = read(PLAN)
        assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
        if sys.argv[1:]==['qualify']:
            qualify(p)
        elif sys.argv[1:]==['games']:
            assert read(OUT/'qualification.json')['protocol']==digest(PLAN)
            with compute_slot(ID):
                run(p)
        else:
            raise SystemExit('use register, qualify or games')
