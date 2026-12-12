"""Replay same-sight attacks while changing only how the defender counts carried boards."""
from collections import defaultdict
from contextlib import closing
import gzip
import json
import os
from pathlib import Path
import random
import shutil
from statistics import mean
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v7_alias_attack.local_check import check_native, private_turns, referee
from benchmarks.v7_target_structure import queen_root_probe as lab

ID = 'local-v7-distinct-carry-defenses-2026-11-27-v1'
PLAN = lab.PLAN.with_name(ID + '.json')
OUT = lab.ROOT / 'results' / ID
ARCHIVE = lab.ROOT / 'results/local-v7-hidden-attack-response-roots-2026-11-27.json'
FIELDS = ('choice', 'positions', 'iterations', 'expansions', 'strategy', 'carriedWorlds', 'rootWorlds',
          'freshWorlds', 'carryDistinct', 'carryPaths', 'carryWanted', 'carryGoal', 'empty')


def register():
    parent = json.loads(lab.PLAN.read_bytes())
    archive = json.loads(ARCHIVE.read_bytes())
    pins = parent['pins'] | archive['pins']
    for path in (Path(__file__).resolve(), ARCHIVE, lab.PLAN, lab.ROOT/'benchmarks/v7_alias_attack/local_check.py'):
        pins[str(path.relative_to(lab.ROOT))] = lab.digest(path)
    cases = archive['hindsightCases']
    assert len(cases) == 20 and len({r['game'] for r in cases}) == 8
    lab.write(PLAN, dict(id=ID, pins=pins, cases=cases, seed=3492900137, bootstrapSeed=3493900137,
        clock='Historical own bank as input. Offline four deterministic search rounds with the same settle passes in both arms and 180 seconds wall safety per update. Serial paired workers on the Mac under the shared compute slot. Log actual expansions. This reconstructs a fresh fixed-work defender, not its historical timed tree.',
        design='Use all 20 previously identified hindsight opportunities in eight Linux games. Freeze the first lexical winning alternative at each origin. Replay the defending private transcript including actual own actions twice at one fresh paired seed per origin. On the final decision only, count distinct carried on-history boards instead of paths toward the ordinary root target. Keep the native sampler, all carried paths, weights, rounds, beliefs and evaluations. Verify the same pre-decision trace, incoming path and distinct counts, and both branches giving the defender identical private observations and legal actions. Once moves are sealed grade each against both the historical attacking move and its hidden alternative.',
        gate='Use the change in immediate king-loss excess (hidden minus original) between ordinary and distinct. Positive means the correction removes susceptibility specific to the hidden move. Include inactive and mutually unavailable cases as zero. Equal weight each origin within each source game and each game across the eight. Require changed admission on at least four origins, at least three net removed excess losses across all origins and a strictly positive lower 95% game-cluster bootstrap bound. Any operational error or one-sided missing search stops for review. A pass motivates a playable attacker and fresh full-game test. This selected panel cannot estimate points or incidence.'))


def build():
    src = OUT / 'sources'
    src.mkdir()
    with ZipFile(lab.ZIP) as archive:
        for item in archive.namelist():
            name = Path(item)
            if name.parent == Path('native') and name.suffix in ('.hpp', '.inc', '.cpp'):
                with archive.open(item) as original, (src/name.name).open('xb') as dest:
                    shutil.copyfileobj(original, dest)
    path = src/'search.hpp'
    code = lab.replace(path.read_text(), '    bool me;', '''    bool me;
    bool distinct_refill = false;
    size_t carry_distinct = 0, carry_paths = 0, carry_goal = 0, carry_wanted = 0;''')
    code = lab.replace(code, 'size_t wanted=goal>in_actual?goal-in_actual:0;', '''
        carry_distinct=represented.size(); carry_paths=in_actual; carry_goal=goal;
        size_t filled=distinct_refill?carry_distinct:in_actual;
        size_t wanted=goal>filled?goal-filled:0;
        carry_wanted=wanted;''')
    path.write_text(code)
    path = src/'brain.cpp'
    marker = 'auto result=bot->search->solve('
    code = lab.replace(path.read_text(), marker, '''const char* target=std::getenv("FOGITOS_DISTINCT_ON_TURN");
                        bot->search->distinct_refill=target && std::stoull(target)==seq;
                        ''' + marker)
    marker = 'choice=uci(result.first);m=std::move(result.second);'
    path.write_text(lab.replace(code, marker, marker + '''
                        m.set("carryDistinct",bot->search->carry_distinct);
                        m.set("carryPaths",bot->search->carry_paths);
                        m.set("carryGoal",bot->search->carry_goal);
                        m.set("carryWanted",bot->search->carry_wanted);'''))
    binary = OUT/'brain'
    subprocess.run(['c++','-std=c++17','-O3','-pthread',path,'-o',binary], check=True)
    return binary


def decision(binary, engine, case, frames, seed, intervention):
    turn = case['ply']//2 + 1
    os.environ['FOGITOS_DISTINCT_ON_TURN'] = str(turn if intervention else 0)
    args = SimpleNamespace(brain=str(binary),engine=str(engine),seed=seed,rounds=4)
    trace = []
    side = case['defender']
    with closing(lab.Worker(args,'candidate',side[0])) as worker:
        for n,(ply,previous,views,bank) in enumerate(private_turns(frames,side,turn),1):
            end = time.monotonic()+180.
            worker.send(lab.wire(n,previous,'-',bank,end,views))
            row = worker.read(end+3)
            assert row and row['seq']==n
            trace.append({k:row[k] for k in FIELDS if k in row})
    assert len(trace)==turn and ply==case['ply']
    return trace


def grade(frames, case, picks):
    ply = case['ply']
    board = referee.FowBoard()
    for f in frames[1:ply]:
        board.push(board.parse_uci(f['move']))
    side = case['defender']=='white'
    assert board.turn != side and frames[ply]['move']==case['played']
    menus = []
    grades = {}
    for attack in [case['played'], min(case['winningAlternatives'])]:
        board.push(board.parse_uci(attack))
        assert referee.observation(board,side)==frames[ply][case['defender']]
        menus.append({m.uci() for m in referee.fow_moves(board)})
        losses = {}
        for move in set(picks+[case['defense']]) - {'-'}:
            assert move in menus[-1]
            board.push(board.parse_uci(move))
            losses[move]=bool(board.is_attacked_by(not side,board.king(side)))
            board.pop()
        grades[attack]=losses
        board.pop()
    original,hidden = grades.values()
    assert menus[0]==menus[1] and not original[case['defense']] and hidden[case['defense']]
    return grades, [int(hidden[m])-int(original[m]) if m!='-' else 0 for m in picks]


def run():
    plan=json.loads(PLAN.read_bytes())
    assert all(lab.digest(lab.ROOT/f)==h for f,h in plan['pins'].items())
    parent=json.loads(lab.PLAN.read_bytes())
    OUT.mkdir(exist_ok=False)
    binary=build()
    os.environ.update(lab.scorer_env(lab.ROOT,sys.executable),FOW_PRIOR_MODEL=str(lab.ROOT/parent['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',FOGITOS_DISTINCT_ON_TURN='0')
    engine=lab.ROOT/parent['engine']
    locations=[(b,engine,dict(os.environ)) for b in (lab.ROOT/parent['brain'],binary)]
    parity={s:check_native(s,locations) for s in ('white','black')}
    lab.write(OUT/'qualification.json',dict(parity=parity,binary=lab.digest(binary)))
    del locations
    records=[]
    try:
        for i,c in enumerate(plan['cases']):
            name='/match/'+c['game']+'/replay.json.gz'
            files=[lab.ROOT/f for f in plan['pins'] if f.endswith(name)]
            assert len(files)==1
            with gzip.open(files[0], 'rt') as handle:
                frames=json.load(handle)['frames']
            traces=[decision(binary,engine,c,frames,plan['seed']+2048*i,a) for a in (False,True)]
            lab.write(OUT/f'origin-{i}-decisions.json',traces)
            a,b=(t[-1] for t in traces)
            assert traces[0][:-1]==traces[1][:-1]
            for k in ('positions','carryDistinct','carryPaths','carryGoal','iterations'):
                assert a.get(k)==b.get(k),(i,k)
            assert ('carryWanted' in a)==('carryWanted' in b)
            activated=False
            if 'carryWanted' in a:
                assert a['carryWanted']==max(0,a['carryGoal']-a['carryPaths'])
                assert b['carryWanted']==max(0,b['carryGoal']-b['carryDistinct'])
                activated=b['carryWanted']>a['carryWanted']
                if not activated:
                    assert a==b
            picks=[a['choice'],b['choice']]
            assert (picks[0]=='-')==(picks[1]=='-')
            grades,excess=grade(frames,c,picks)
            row=dict(game=c['game'],ply=c['ply'],decisions=[a,b],grades=grades,activated=activated,
                     addedFresh=b.get('freshWorlds',0)-a.get('freshWorlds',0),effect=excess[0]-excess[1])
            lab.write(OUT/f'origin-{i}.json',row)
            records.append(row)
    except Exception as e:
        lab.write(OUT/'failure.json',dict(completed=len(records),error=repr(e)))
        raise
    games=defaultdict(list)
    for row in records:
        games[row['game']].append(row['effect'])
    effects=[mean(xs) for xs in games.values()]
    rng=random.Random(plan['bootstrapSeed'])
    interval=sorted(mean(rng.choices(effects,k=len(effects))) for _ in range(10000))
    active=sum(r['activated'] for r in records)
    net=sum(r['effect'] for r in records)
    lab.write(OUT/'result.json',dict(origins=len(records),games=len(games),changedAdmission=active,
              addedBoards=sum(r['addedFresh'] for r in records),netRemovedExcess=net,byGame=dict(games),
              meanEffect=mean(effects),gamePaired95=[interval[249],interval[9749]],
              qualifies=active>=4 and net>=3 and interval[249]>0))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with lab.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
