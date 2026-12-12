"""A Sketch5-only fork of a once-replayed pair of private Fogitos workers."""
from contextlib import ExitStack
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import runpy
import shutil
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
MAIN = Path('/mnt/md0/jcliu/fog-of-war')
ARENA = Path('/mnt/md0/jcliu/fow-arena-route')
sys.path.insert(0, str(MAIN))
from benchmarks.v6_live_forks import controller, family

PLAN = json.loads((HERE / 'fork_protocol.json').read_text())
PACKAGES = ('v11-rc13', 'v10-rc19', 'v9-rc3', 'v8-rc2')
CASES = json.loads(gzip.decompress((HERE / 'cases.json.gz').read_bytes()))
SOURCE = Path(controller.player.__file__).read_text()
REPLAY = controller.make_controller(controller.replace(
    SOURCE, "actual='-' if prefix or not standby else choice",
    "actual='-' if prefix or not standby else (getattr(args,'archive_feedback',None) or choice)"))


def save(path, value):
    if path.exists():
        raise FileExistsError(path)
    partial = path.with_suffix('.partial')
    with partial.open('x') as out:
        json.dump(value, out, separators=(',', ':'))
    partial.rename(path)


def build(name):
    original = ARENA / 'release' / name
    lab = HERE / 'packages' / name
    shutil.copytree(original, lab, ignore=shutil.ignore_patterns('__pycache__'))
    if (lab/'player.py').read_text() != SOURCE:
        raise ValueError('The supervisor does not match the fork adapter')
    header = (MAIN/'benchmarks/v6_live_forks/snapshot.hpp').read_text()
    header = controller.replace(header, 'inline void snapshot(', 'template<class Restore> inline void snapshot(')
    header = controller.replace(header, 'Fallback& fallback,bool empty){',
                                'Fallback& fallback,bool empty,Restore restore){')
    header = controller.replace(header, '    if(agent)for(auto& e:agent->evaluators)e->restart();',
                                '    if(agent)for(auto& e:agent->evaluators)e->restart();\n    restore();')
    (lab/'native/snapshot.hpp').write_text(header)
    source = lab/'native/brain.cpp'
    code = controller.replace(source.read_text(), 'using namespace obscuro;', '#include "snapshot.hpp"\nusing namespace obscuro;')
    hook = '''            if(line.rfind("LABSNAP ",0)==0){
                const bool has_model=bool(model);
                const bool bound=has_model && bot && bot->search && bot->search->sampler_client==model.get();
                std::vector<std::string> history;
                if(has_model){history=std::move(model->events);model.reset();}
                lab::snapshot(line.substr(8),bot.get(),fallback,empty,[&](){
                    if(has_model){
                        model=std::make_unique<PlacementClient>(side);
                        model->events=std::move(history);
                        // Synchronize the backing process with the seat's private history off the game clock.
                        if(!model->events.empty())model->evaluate({Placement{}},now()+60.);
                        if(bound)bot->search->sampler_client=model.get();
                    }
                });
                continue;
            }
'''
    source.write_text(controller.replace(code, '            size_t seq,count;', hook+'            size_t seq,count;'))
    subprocess.run(['c++','-O3','-std=c++17','-pthread',str(source),'-o',str(lab/'bin/brain')], check=True)
    return lab


def seat(name, color, seed, rounds, scope):
    pkg = HERE/'packages'/name
    env = runpy.run_path(str(pkg/'launch.py'))['DEFAULTS'].copy()
    env.update(FOW_TACTICAL32='tactical', FOW_STREAMED_SEARCH='0', FOW_PRIOR_PYTHON=sys.executable,
               FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),
               FOW_PRIOR_MODEL=str(pkg/'model'), OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    args = SimpleNamespace(role='candidate', laboratory=True, brain=str(pkg/'bin/brain'),
                           engine=str(pkg/'bin/stockfish14'), rounds=rounds, seed=seed)
    with patch.dict(os.environ, env):
        result = controller.Seat(REPLAY, args, color[0])
    scope.callback(result.close)
    return result


def checkpoint(case, scope, qualification):
    side = int(case['color']=='black')
    seats = []
    for i,color in enumerate(family.COLORS):
        name = 'v11-rc13' if i==side else case['opponent']
        seats.append(seat(name,color,case['seed']+1_000_000*(i!=side),4 if qualification else 0,scope))
    game = family.Game()
    endpoint = 4+side if qualification else case['ply']
    agreed = [0,0]
    for ply in range(endpoint+1):
        frame, following = case['frames'][ply:ply+2]
        if game.frames[-1] != frame or family.referee.outcome(game.board,game.repetitions):
            raise ValueError(('archive prefix mismatch',case['id'],ply))
        i = game.seat
        seats[i].args.archive_feedback = following['move'] if ply<endpoint else None
        row, failure = family.decide(game,seats)
        if failure:
            raise ValueError(('prefix worker failed',case['id'],ply,failure))
        after = following['clocks']
        if after[1-i]!=frame['clocks'][1-i] or not 0<=after[i]-2<=frame['clocks'][i]+1e-6:
            raise ValueError(('archived clock mismatch',case['id'],ply))
        game.clocks[i] = after[i]-2
        agreed[i] += row['move']==following['move']
        if ply<endpoint and family.commit(game,row,following['move']):
            raise ValueError(('illegal archived action',case['id'],ply))
    for current in seats:
        current.args.archive_feedback = None
        if current.context is None:
            raise ValueError('A busy supervisor cannot be forked')
    if not qualification and (following['move']!=case['played'] or game.seat!=side):
        raise ValueError('archive decision mismatch')
    return game,seats,row,agreed


def continuation(game,seats,row,move,expected_clocks,stop_after):
    branch=copy.deepcopy(game)
    with ExitStack() as scope:
        copies,receipts=family.clone(seats,scope,branch.seat,move)
        signature=[(r['seq'],r['workers']) for r in receipts]
        if family.commit(branch,row,move) or branch.frames[-1]['clocks']!=expected_clocks:
            raise ValueError('branch clock or move mismatch')
        branch.clocks=list(expected_clocks)
        moves=[]
        while True:
            outcome=family.referee.outcome(branch.board,branch.repetitions)
            if outcome:
                ending=dict(result=outcome[0],reason=outcome[1],failedSide=None)
                break
            if len(branch.board.move_stack)>=1000:
                ending=dict(result='1/2-1/2',reason='Move limit reached',failedSide=None)
                break
            if stop_after is not None and len(moves)>=stop_after:
                ending=dict(result='*',reason='qualification only',failedSide=None)
                break
            answer, failure=family.decide(branch,copies)
            if failure:
                ending=failure
                break
            moves.append(answer['move'])
            ending=family.commit(branch,answer)
            if ending:
                break
        return dict(signatures=signature,clocks=expected_clocks,move=move,moves=moves,ending=ending,
                    finalClocks=branch.clocks,frames=branch.frames[len(game.frames):])


def run_case(case, dest, qualification=False):
    with ExitStack() as scope:
        game,seats,row,agreed=checkpoint(case,scope,qualification)
        ply=len(game.trace)
        moves={'search':case['search'],'played':case['played']}
        if qualification:
            moves=dict.fromkeys(moves,case['frames'][ply+1]['move'])
        order=list(moves)
        random.Random(str(PLAN['orderSeed'])+case['id']).shuffle(order)
        save(dest/'origin.json',dict(id=case['id'],ply=ply,privatePrefixAgreement=agreed,
             reproducedFinal=row['move'],positions=row.get('positions'),carriedWorlds=row.get('carriedWorlds'),
             originalSearch=row.get('kingSearchedMove'),order=order,preMoveClocks=case['frames'][ply]['clocks']))
        pair={}
        for arm in order:
            tail=continuation(game,seats,row,moves[arm],case['frames'][ply+1]['clocks'],2 if qualification else None)
            with gzip.open(dest/f'{arm}.json.gz','xt') as handle:
                json.dump(tail,handle,separators=(',',':'))
            pair[arm]=tail
        a,b=pair.values()
        if a['signatures']!=b['signatures'] or a['clocks']!=b['clocks']:
            raise ValueError('Mismatched fork state')
        if qualification and (a['moves']!=b['moves'] or len(a['moves'])!=2 or a['ending']!=b['ending']):
            raise ValueError('Same-action twin qualification failed')
        save(dest/'result.json',dict(id=case['id'],pair=case['pair'],color=case['color'],opponent=case['opponent'],
             results={arm:branch['ending'] for arm,branch in pair.items()}))


if __name__=='__main__':
    thp = runpy.run_path(str(ARENA/'release/v11-rc13/thp_policy.py'))['configure'](allow_unsupported=False)
    if thp['disabled'] is not True:
        raise RuntimeError('Unverified release memory policy')
    print(json.dumps({'workerMemoryPolicy':thp}),flush=True)
    if sys.argv[1]=='build':
        for name in PACKAGES:
            pkg=build(name)
            results=[]
            for path in [ARENA/'release'/name,pkg]:
                raw=subprocess.check_output([sys.executable,'-B',HERE/'parity.py',path],text=True)
                results.append(json.loads(raw.splitlines()[-1]))
            if results[0]!=results[1]:
                raise ValueError(('Release parity failed',name))
            save(HERE/f'parity-{name}.json', dict(brain=hashlib.sha256((pkg/'bin/brain').read_bytes()).hexdigest(),rows=results[0]))
    else:
        case=next(c for c in CASES if c['id']==sys.argv[2])
        run_case(case,Path(sys.argv[3]),sys.argv[1]=='qualify')
