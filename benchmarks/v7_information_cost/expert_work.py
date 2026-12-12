"""Compare actual strong-team choices with v7 under expensive private histories."""
from collections import Counter
from contextlib import closing
import ctypes
from hashlib import sha256
import json
from pathlib import Path
from random import Random
from statistics import mean
import subprocess
from tempfile import TemporaryDirectory

from benchmarks.greek_gift_model.prepare_defense import DATA, OUT as ARCHIVE, ROOT, compute_slot, hash_file, read, save
from benchmarks.v7_compiled_view.study import release_belief
from benchmarks.v7_information_cost.expensive_pairs import NativeBelief, forecast, referee

PLAN = Path(__file__).with_name('expert-work-protocol.json')
OUT = ROOT/'results'/read(PLAN)['id']
PANELS = read(ROOT/'benchmarks/greek_gift_model/private_scouting_protocol.json')['panels']


def build(temp):
    plan = read(ROOT/'benchmarks/v7_compiled_view/protocol.json')
    source = release_belief(plan)
    assert sha256(source).hexdigest() == plan['beliefSha256']
    cpp, lib = temp/'belief.cpp', temp/'belief.so'
    cpp.write_bytes(source + b"""
extern "C" uint64_t possible_replies(void* ptr) {
    uint64_t total = 0;
    for(const auto& state : static_cast<Pool*>(ptr)->states)
        moves(state, state.turn, [&](Move) { ++total; });
    return total;
}
""")
    subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',cpp,'-o',lib],check=True)
    save(OUT/'build.json',dict(package=plan['archiveSha256'],belief=plan['beliefSha256'],binary=hash_file(lib),
                               protocol=hash_file(PLAN),runner=hash_file(Path(__file__)),predictor=hash_file(Path(__file__).with_name('expensive_pairs.py'))))
    return lib


def enroll():
    refs = read(ARCHIVE/'v30-hidden-checks.json')['games']
    refs = sorted(refs,key=lambda g:sha256((g['id']+'expert-work-1').encode()).digest())
    chosen = set()
    cases = []
    for panel, source in PANELS.items():
        source = ROOT/source
        assert read(source/'result.json')['complete']
        protocol = read(source/'protocol.json')
        wirepath = ROOT/protocol['wire']
        assert hash_file(wirepath) == protocol['hashes'][protocol['wire']]
        wires = read(wirepath)
        for side in ('white','black'):
            accepted = 0
            for ref in refs:
                gid = ref['id']
                wire = wires[gid]
                if gid in chosen or wire['side'] != side:
                    continue
                dest = source/'histories'/gid
                choices = read(dest/'accepted.json')
                traces = [json.loads(line) for line in (dest/'native.jsonl').read_text().splitlines()]
                assert len(choices) == len(traces) == len(wire['turns'])
                for turn, (choice,e,decision) in enumerate(zip(choices[:40],traces[:40],wire['turns'][:40]),1):
                    assert choice['move'] == e['move'] and choice['ply'] == decision['ply']
                    if e['decisionSource']!='search' or e['positions']<58364 or e['overflowUpdates'] or e['reserveSuccesses']:
                        continue
                    seed = int.from_bytes(sha256(gid.encode()).digest()[:4],'big')
                    cases.append(dict(id=gid,panel=panel,side=side,seed=seed,turn=turn,ply=choice['ply'],
                                      positions=e['positions'],actions=[decision['committed'],choice['move']],
                                      replay=ref['sha256'],trace=hash_file(dest/'native.jsonl')))
                    chosen.add(gid)
                    accepted += 1
                    break
                if accepted==6:
                    break
    return cases


def get_frames(case):
    path = DATA/'replays'/(case['id']+'.json')
    assert hash_file(path)==case['replay']
    game = read(path)
    assert (game[case['side']]=='Greek Gift') == (case['panel']=='Greek Gift v30')
    return game['frames']


def pool_from_private(case,frames,lib):
    side = case['side']
    pool = NativeBelief(side=='white',capacity=4_000_000,library=lib)
    for i in range(case['ply']+1):
        pool.observe(frames[i][side])
        if i<case['ply'] and i%2==int(side=='black'):
            pool.record_move(referee.chess.Move.from_uci(frames[i+1]['move']))
    assert len(pool.positions)==case['positions'], case['id']
    return pool


def fork(case,pool,frames):
    board=referee.FowBoard()
    ledger=Counter([referee.position_key(board)])
    ply=case['ply']
    for f in frames[1:ply+1]:
        board.push(board.parse_uci(f['move']))
        ledger[referee.position_key(board)]+=1
    side=board.turn
    assert side==(case['side']=='white')
    counter=pool.lib.possible_replies
    counter.argtypes,counter.restype=[ctypes.c_void_p],ctypes.c_uint64
    forks=[]
    views=[]
    for index,action in enumerate(case['actions']):
        move=board.parse_uci(action)
        assert move in referee.fow_moves(board)
        board.push(move)
        key=referee.position_key(board)
        ledger[key]+=1
        enemy_view=referee.observation(board,not side)
        own_view=referee.observation(board,side)
        menu=sorted(m.uci() for m in referee.fow_moves(board))
        views.append((enemy_view,menu))
        end=referee.outcome(board,ledger)
        result=dict(terminal=end)
        if not end:
            with closing(pool.clone()) as after:
                after.record_move(move)
                after.observe(own_view)
                result.update(parents=len(after.positions),work=counter(after.handle))
                if index==0 and ply+2<len(frames)-1:
                    assert frames[ply+1]['move']==action and own_view==frames[ply+1][case['side']]
                    after.observe(frames[ply+2][case['side']])
                    assert after.lib.fb_generated(after.handle)==result['work']
        forks.append(result)
        ledger[key]-=1
        board.pop()
    return dict(forks=forks,opponentSame=views[0]==views[1],sameVisibleBoard=views[0][0]==views[1][0])


def summarize(cases):
    eligible=[r for r in cases if all('work' in v for v in r['forks']) and r['opponentSame'] and len(set(r['actions']))==2]
    for r in cases:
        a,b=r['forks']
        r['score']=(b['work']-a['work'])/(b['work']+a['work']) if r in eligible else 0.
    by_side={s:[r['score'] for r in cases if r['side']==s] for s in ('white','black')}
    rng=Random(278191)
    draws=sorted(mean(x for v in by_side.values() for x in rng.choices(v,k=len(v))) for _ in range(4000))
    return dict(origins=len(cases),distinct=sum(len(set(r['actions']))==2 for r in cases),eligible=len(eligible),
                mean=mean(r['score'] for r in cases),interval=[draws[99],draws[3899]],bySide={s:mean(v) for s,v in by_side.items()})


def main():
    OUT.mkdir()
    cases=enroll()
    save(OUT/'roster.json',cases)
    with TemporaryDirectory() as temp:
        lib=build(Path(temp))
        forecasts=[]
        for case in cases:
            with closing(pool_from_private(case,get_frames(case),lib)) as pool:
                forecasts.append(forecast(pool,case))
        save(OUT/'private-forecasts.json',forecasts)
        results=[]
        for case,prediction in zip(cases,forecasts,strict=True):
            frames=get_frames(case)
            with closing(pool_from_private(case,frames,lib)) as pool:
                results.append(dict(**case,**fork(case,pool,frames),prediction=prediction))
        panels={panel:summarize([r for r in results if r['panel']==panel]) for panel in PANELS}
    greek=panels['Greek Gift v30']
    passed=greek['eligible']>=8 and greek['mean']>=.05 and greek['interval'][0]>0 and min(greek['bySide'].values())>0 and panels['Top-30 opposing seats']['mean']>=0
    save(OUT/'result.json',dict(panels=panels,passed=passed,origins=results))
    print(json.dumps(dict(panels=panels,passed=passed)))


if __name__=='__main__':
    with compute_slot('Compare large-belief private choices made by strong teams and Fogitos'):
        main()
