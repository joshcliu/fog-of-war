"""Price scouting alternatives that frozen v7 itself mixes in large exact beliefs."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import ctypes
import gzip
import json
from pathlib import Path
from random import Random
import subprocess
import sys
import tempfile

from benchmarks.compute_slot import compute_slot, ROOT
from benchmarks.v7_compiled_view.study import release_belief
sys.path[:0] = [str(ROOT / 'agent'), str(ROOT / 'vendor/mit-starter')]
import referee
from reference.native import NativeBelief


FIELD = ROOT / 'results/sketch5-v7-opening-credit-field-2026-11-22-v1'
OUT = ROOT / 'results/local-v7-expensive-scouting-pairs-2026-11-22-v1'
PROTOCOL = Path(__file__).with_name('expensive-pairs-protocol.json')


def save(name, data):
    with (OUT / name).open('x') as f:
        json.dump(data, f, indent=2)
        f.write('\n')


def gamepath(row):
    return FIELD / 'match' / row['id']


def enroll():
    roster = json.loads((FIELD / 'match-roster.json').read_text())
    strata = defaultdict(list)
    for row in roster:
        if row['arm'] == 'ordinary':
            strata[row['opponent'],row['color']].append(row)
    selected = []
    seeds = set()
    for _, group in sorted(strata.items()):
        take = 0
        for game in sorted(group,key=lambda g:sha256(('scout-expensive-1|'+g['id']).encode()).digest()):
            if game['seed'] in seeds:
                continue
            path = gamepath(game) / (game['color'] + '.jsonl.gz')
            if not path.exists():
                continue
            with gzip.open(path,'rt') as f:
                for line in f:
                    row = json.loads(line)
                    if row['decisionSource'] != 'search' or row['positions'] < 58364 or row['overflowUpdates'] or row['reserveSuccesses']:
                        continue
                    moves = row['strategy']
                    native = row['move']
                    options = sorted((k for k in moves if k!=native and moves[k]>=.20),key=lambda m:(-moves[m],m))
                    if moves.get(native,0) < .20 or not options:
                        continue
                    other = options[0]
                    selected.append(dict(id=game['id'],seed=game['seed'],side=game['color'],opponent=game['opponent'],
                                         turn=row['decision'],positions=row['positions'],actions=[native,other],p=[moves[native],moves[other]],
                                         replay=sha256((gamepath(game)/'replay.json.gz').read_bytes()).hexdigest()))
                    seeds.add(game['seed'])
                    take += 1
                    break
            if take == 2:
                break
    return selected


def build(temp):
    plan = json.loads((ROOT / 'benchmarks/v7_compiled_view/protocol.json').read_text())
    source = release_belief(plan)
    assert sha256(source).hexdigest() == plan['beliefSha256']
    cpp, library = temp/'belief.cpp', temp/'belief.so'
    cpp.write_bytes(source + b'''
extern "C" uint64_t count_possible_replies(void *handle) {
    uint64_t replies = 0;
    for (const auto& state : static_cast<Pool*>(handle)->states) {
        moves(state, state.turn, [&](Move){ ++replies; });
    }
    return replies;
}
''')
    subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',cpp,'-o',library],check=True)
    save('build.json', dict(archive=plan['archiveSha256'],belief=plan['beliefSha256'],
                            instrumented=sha256(cpp.read_bytes()).hexdigest(),binary=sha256(library.read_bytes()).hexdigest(),
                            protocol=sha256(PROTOCOL.read_bytes()).hexdigest()))
    return library


def frames_for(case):
    with gzip.open(gamepath(case)/'replay.json.gz','rt') as f:
        return json.load(f)['frames']


def ply_for(case):
    return (case['turn']-1)*2 + int(case['side']=='black')


def pool_for(case, library):
    pool = NativeBelief(case['side']=='white',capacity=4_000_000,library=library)
    frames = frames_for(case)
    for i in range(ply_for(case)+1):
        pool.observe(frames[i][case['side']])
        if i < ply_for(case) and i%2 == int(case['side']=='black'):
            pool.record_move(referee.chess.Move.from_uci(frames[i+1]['move']))
    assert len(pool.positions) == case['positions']
    return pool


def forecast(pool, case):
    n = 128
    side = case['side']=='white'
    sample = pool.sample(n, Random(case['seed']+411))
    assert len(sample)==n
    same = 0
    predictions = [[],[]]
    exposures = [0,0]
    for board in sample:
        opponent_views = []
        for idx, action in enumerate(case['actions']):
            move = referee.chess.Move.from_uci(action)
            assert move in referee.fow_moves(board)
            board.push(move)
            own_view = referee.observation(board,side)
            opponent_views.append(referee.observation(board,not side))
            king = board.king(side)
            exposed = king is None or board.is_attacked_by(not side,king)
            exposures[idx] += int(exposed)
            survives = not exposed and board.king(not side) is not None and board.halfmove_clock<100
            count = len(referee.fow_moves(board)) if survives else 0
            predictions[idx].append((own_view,count))
            board.pop()
        same += int(opponent_views[0] == opponent_views[1])
    expected = []
    for option in predictions:
        group_total = Counter()
        for view,reply_count in option:
            group_total[view] += reply_count
        work = sum(group_total[view]-replies for view,replies in option if replies)
        expected.append(work*case['positions']/(n*(n-1)))
    return dict(id=case['id'], expected=expected, opponentSame=same/n, sampledKingExposures=exposures)


def realized(pool, case):
    frames = frames_for(case)
    side = case['side']=='white'
    ply = ply_for(case)
    board = referee.FowBoard()
    visits = Counter([referee.position_key(board)])
    for frame in frames[1:ply+1]:
        board.push(referee.chess.Move.from_uci(frame['move']))
        visits[referee.position_key(board)] += 1
    assert referee.observation(board,side)==frames[ply][case['side']]
    counter = pool.lib.count_possible_replies
    counter.argtypes, counter.restype = [ctypes.c_void_p], ctypes.c_uint64
    rows = []
    opposing = []
    for i,action in enumerate(case['actions']):
        move = referee.chess.Move.from_uci(action)
        board.push(move)
        key = referee.position_key(board)
        visits[key] += 1
        end = referee.outcome(board,visits)
        own = referee.observation(board,side)
        opposing.append(referee.observation(board,not side))
        if end:
            rows.append(dict(terminal=end))
        else:
            with closing(pool.clone()) as branch:
                branch.record_move(move)
                branch.observe(own)
                replies = counter(branch.handle)
                rows.append(dict(parents=len(branch.positions), generated=replies))
                if i==0 and ply+2 < len(frames):
                    assert own == frames[ply+1][case['side']] and action==frames[ply+1]['move']
                    branch.observe(frames[ply+2][case['side']])
                    assert branch.lib.fb_generated(branch.handle)==replies
        visits[key] -= 1
        board.pop()
    return dict(actual=rows,sameOpponentView=opposing[0]==opposing[1])


def main():
    OUT.mkdir()
    cases = enroll()
    save('roster.json',cases)
    with tempfile.TemporaryDirectory() as temp:
        library = build(Path(temp))
        private = []
        for case in cases:
            with closing(pool_for(case,library)) as pool:
                private.append(forecast(pool,case))
        save('private-forecasts.json',private)
        report = []
        for case, predicted in zip(cases,private,strict=True):
            with closing(pool_for(case,library)) as pool:
                row = dict(**case, **realized(pool,case), prediction=predicted)
            report.append(row)
    comparable = [r for r in report if all('generated' in a for a in r['actual'])
                  and r['actual'][0]['generated']!=r['actual'][1]['generated'] and len(set(r['prediction']['expected']))==2]
    correct = 0
    large = 0
    for r in comparable:
        p = r['prediction']
        cheap = int(p['expected'][1]<p['expected'][0]); other = 1-cheap
        work = [a['generated'] for a in r['actual']]
        correct += int(work[cheap]<work[other])
        large += int(work[cheap]<=.75*work[other] and p['expected'][cheap]<=.75*p['expected'][other]
                     and p['sampledKingExposures'][cheap]<=p['sampledKingExposures'][other] and r['sameOpponentView'])
    summary = dict(eligible=len(cases), comparable=len(comparable), correctlyOrdered=correct,
                   largeConcealedReductions=large, passed=len(comparable)>=6 and correct*3>=2*len(comparable) and large>=2)
    save('result.json',dict(summary=summary,cases=report))
    print(json.dumps(summary))


if __name__ == '__main__':
    with compute_slot('Measure exact next-update work on costly private decision pairs'):
        main()
