"""Fork both policies from the same reconstructed private v7 state and archived clocks."""
from contextlib import ExitStack
import gzip
import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v5_deadline_reserve import player
from benchmarks.v6_live_forks.controller import make_controller, replace
from benchmarks.v7_target_response import study as parent
from benchmarks.v7_target_points import archive_fork_scores as scoring

field, live, forks, shared = parent.field, parent.live, parent.forks, parent.shared
COLORS = ('white','black')
# Only the previous own move used as feedback differs during archive replay.
# After reaching the decision, the same supervisor follows its own outputs again.
REPLAY = make_controller(replace(Path(player.__file__).read_text(),
    "actual='-' if prefix or not standby else choice",
    "actual='-' if prefix or not standby else (getattr(args,'archived_feedback',None) or choice)"))


def build(plan,out):
    with TemporaryDirectory(dir=out) as tmp:
        src = Path(tmp)/'v7'
        shutil.copytree(ROOT/plan['frozenExperiment']/'sources',src)
        for source,name in [('v7_target_response/menu.hpp','target_menu.hpp'),('v7_shadow_reply/menu_support.hpp','menu_support.hpp')]:
            shutil.copyfile(ROOT/'benchmarks'/source,src/name)
        file = src/'brain.cpp'
        code = replace(file.read_text(), 'using namespace obscuro;',
                       '#include "target_menu.hpp"\n#include "menu_support.hpp"\nusing namespace obscuro;')
        marker = '        while(std::getline(std::cin,line)){'
        file.write_text(replace(code, marker, marker+'''
            if(line=="LABARCHIVEPOINTS"){
                if (!bot || empty || !bot->search || !bot->search->actual) {
                    std::cout<<"null"<<std::endl;
                } else {
                    auto& s=*bot->search;
                    if (s.actual->identity!=Identity{s.me,bot->history})
                        throw std::runtime_error("stale archive search");
                    if (shadow_reply::menu_support(s).mass>0.)
                        std::cout<<target_response::menu(*bot).json()<<std::endl;
                    else std::cout<<"null"<<std::endl;
                }
                continue;
            }'''))
        parent.builder.forkable(src,out)
    files = [out/'brain',*sorted((out/'sources').glob('*'))]
    shared.save(out/'build.json',{str(p.relative_to(out)):shared.sha(p) for p in files if p.is_file()})


def replay(plan, origin, scope, *, fixed=False, released=False, turn=None):
    folder = ROOT/origin['folder']
    spec = forks.read(folder/'spec.json')
    with gzip.open(folder/'replay.json.gz','rt') as f:
        frames = json.load(f)['frames']
    side = origin['side']
    endpoint = 2*((turn or origin['turn'])-1)+side
    seats = []
    for i,color in enumerate(COLORS):
        key = 'frozenExperiment' if released else ('output' if i==side else 'baseLaboratory')
        args = SimpleNamespace(brain=str(ROOT/plan[key]/'brain'),seed=spec[color+'Seed'],role='candidate',
                               engine=str(ROOT/plan['stockfish']),rounds=4 if fixed else 0,laboratory=True)
        seat = live.Seat(REPLAY,args,'wb'[i])
        scope.callback(seat.close)
        seats.append(seat)
    g = live.Game()
    trace = []
    for ply in range(endpoint+1):
        ref = frames[ply]
        assert g.frames[-1] == ref and not live.end(g)
        i = g.seat
        archive_move = frames[ply+1]['move']
        forced = ply < len(spec['opening'])
        seats[i].args.archived_feedback = archive_move if ply < endpoint else None
        if forced:
            assert archive_move == spec['opening'][ply] and seats[i].gen.send('prefix '+archive_move) is None
        row, failure = live.decide(g,seats)
        if failure:
            return dict(replayFailure=failure,ply=ply)
        trace.append({k:row.get(k) for k in ('move','decisionSource','positions','rootWorlds','iterations','strategy')})
        if forced:
            assert row['move'] == archive_move
        clocks = frames[ply+1]['clocks']
        assert clocks[1-i]==ref['clocks'][1-i] and 0<=clocks[i]-2<=ref['clocks'][i]+1e-5
        g.clocks[i] = clocks[i]-2
        if ply < endpoint:
            assert live.commit(g,row,move=archive_move) is None
    for seat in seats:
        seat.args.archived_feedback = None
    assert g.seat==side and row['decision']==(turn or origin['turn'])
    return dict(game=g,seats=seats,answer=row,archived=archive_move,clocks=clocks,trace=trace)


def menu(state):
    raw = field.read_finished(state['seats'][state['game'].seat].workers[0],'LABARCHIVEPOINTS')
    if raw is None:
        return None
    prices = raw['menu']
    assert all(len(x)==7 and all(math.isfinite(v) for v in x) for x in prices.values())
    assert set(prices)=={m.uci() for m in live.referee.fow_moves(state['game'].board)}
    return prices


def paired(state, moves, seed, dest, rep, *, fixed=False):
    order = list(moves)
    random.Random(seed).shuffle(order)
    tails = {}
    for arm in order:
        tails[arm] = forks.continuation(state['game'],state['seats'],dict(postDecisionClocks=state['clocks']),
                                        moves[arm],seed,dest,f'{arm}-{rep}',fixed)
    a,b = tails.values()
    assert field.base.signature(a['snapshot'])==field.base.signature(b['snapshot'])
    assert a['probes']==b['probes'] and a['postDecisionClocks']==b['postDecisionClocks']==state['clocks']
    if fixed:
        assert a['moves']==b['moves'] and a['outcome']==b['outcome'] and not a['outcome'].get('failedSide')
    shared.save(dest/f'pair-{rep}.json',tails)
    return dict(seed=seed,outcomes={arm:t['outcome'] for arm,t in tails.items()})


def qualify(plan, dest):
    receipts = {}
    for side in (0,1):
        origin = next(o for o in plan['origins'] if o['side']==side and o['split']=='development')
        with ExitStack() as scope:
            expected = replay(plan,origin,scope,fixed=True,released=True,turn=4)['trace']
        with ExitStack() as scope:
            state = replay(plan,origin,scope,fixed=True,turn=4)
            assert expected==state['trace'] and state['answer']['decisionSource']=='search'
            assert menu(state) and menu(state)==menu(state)
            move = state['answer']['move']
            folder = dest/COLORS[side]
            folder.mkdir()
            paired(state,dict(native=move,repeat=move),plan['qualifySeed']+8*side,folder,0,fixed=True)
            receipts[COLORS[side]] = dict(origin=origin['index'],move=move,parityPlies=len(expected))
    return receipts


def collect(plan, origin, dest):
    row = dict(origin, enrolled=False)
    with ExitStack() as scope:
        state = replay(plan,origin,scope)
        if 'replayFailure' in state:
            return row | state | dict(reason='reconstruction forfeit')
        answer = state['answer']
        native = answer['move']
        assert state['archived']==origin['archivedMove']
        row.update(native=native, archivedAgrees=native==state['archived'], clocks=state['clocks'])
        if answer['decisionSource']!='search' or any(s.context is None for s in state['seats']):
            return row | dict(reason='private search or snapshot unavailable')
        prices = menu(state)
        if prices is None:
            return row | dict(reason='no weighted private roots')
        alternative, probability = parent.policy.propose(prices,native,origin['proposalSeed'])
        if alternative is None:
            return row | dict(reason='only legal move')
        row.update(enrolled=True,menu=prices,alternative=alternative,proposalProbability=probability[alternative])
        shared.save(dest/'choice-before-outcome.json',row)
        moves = dict(native=native, alternative=alternative)
        row['replicates'] = [paired(state,moves,seed,dest,j) for j,seed in enumerate(origin['futureSeeds'])]
    return row


def stage(plan,path,name,indices,lanes):
    out = ROOT/plan['output']
    def worker(index,lane):
        dest = out/name/str(index)
        dest.mkdir(parents=True,exist_ok=False)
        receipt = field.lanes.run_logged([sys.executable,'-Bu',__file__,path,name,str(index)],dest/'worker',lane,timeout=10800)
        if receipt['returncode']:
            raise RuntimeError(f'{name}/{index}: '+(dest/'worker/stderr.txt').read_text()[-1800:])
        return dict(ok=True,row=forks.read(dest/'receipt.json'))
    def publish(item):
        with (out/(name+'-closed.jsonl')).open('a') as f:
            print(json.dumps(item),file=f)
    closed = shared.schedule(indices,lanes,worker,publish)
    errors = [r for r in closed if not r['ok']]
    if errors or len(closed)!=len(indices):
        shared.save(out/'failure.json',dict(stage=name,returned=len(closed),errors=errors))
        raise RuntimeError(f'Incomplete {name} stage')
    return [r['row'] for r in closed]


def run(plan,path):
    out = ROOT/plan['output']
    assert forks.state()==1
    for name,digest in (plan['hashes']|plan['remoteHashes']).items():
        assert shared.sha(ROOT/name)==digest,name
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    build(plan,out)
    allocation = shared.hardware(plan['resources'],min(len(plan['origins']),plan['resources']['maximumWorkers']))
    lanes = shared.bounded.LANES = allocation['lanes']
    shared.save(out/'allocation.json',allocation)
    stage(plan,path,'qualification',[0],lanes)
    for split in ('development','held-out'):
        indices = [o['index'] for o in plan['origins'] if o['split']==split]
        random.Random(plan['bootstrapSeed']).shuffle(indices)
        rows = stage(plan,path,split,indices,lanes)
        specs = plan['origins']
        assert sorted(r['index'] for r in rows)==sorted(indices)
        for row in rows:
            assert all(row[k]==v for k,v in specs[row['index']].items())
            if row['enrolled']:
                assert [r['seed'] for r in row['replicates']]==row['futureSeeds']
                assert all(o['result'] in scoring.analyze.WHITE for rep in row['replicates'] for o in rep['outcomes'].values())
        forfeits = [r['index'] for r in rows if r.get('replayFailure') or any(
            o.get('failedSide') for rep in r.get('replicates',[]) for o in rep['outcomes'].values())]
        summary = dict(scheduled=len(rows),eligible=sum(r['enrolled'] for r in rows),
                       terminalBranches=sum(2*len(r.get('replicates',[])) for r in rows),forfeitOrigins=forfeits)
        shared.save(out/(split+'-summary.json'),summary)
        if split=='development':
            model = scoring.fit(plan,rows)
            shared.save(out/'weights.json',model)
            model_hash = shared.sha(out/'weights.json')
        else:
            assert shared.sha(out/'weights.json')==model_hash
            result = scoring.grade(plan,forks.read(out/'weights.json'),rows)
            training = forks.read(out/'development-summary.json')
            result['earnsWholeGameReplication'] &= not training['forfeitOrigins']
            for name,digest in forks.read(out/'build.json').items():
                assert shared.sha(out/name)==digest
            shared.save(out/'result.json',result|dict(development=training,heldOut=summary,modelSha256=model_hash))


if __name__=='__main__':
    path = Path(sys.argv[1]).resolve()
    plan = forks.read(path)
    if len(sys.argv)==2:
        with forks.compute_slot(plan['id']):
            run(plan,path)
    else:
        field.base.parent.configure(plan)
        name,index = sys.argv[2],int(sys.argv[3])
        dest = ROOT/plan['output']/name/str(index)
        row = qualify(plan,dest) if name=='qualification' else collect(plan,plan['origins'][index],dest)
        shared.save(dest/'receipt.json',row)
