"""Native CFR oracle/trajectory qualification and paired fixed-graph benchmarks."""
import argparse
import itertools
import json
import math
from pathlib import Path
import random
import resource
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from research.sampled_solver.finite import Game, regret_policy
from research.sampled_solver.external import sampled_deltas, dense_deltas
from research.sampled_solver import kuhn
from benchmarks.sampled_solver.external_probe import hidden_actions_tree, path_oracle
from benchmarks.sampled_solver.probe import save, distance


def graph_text(game):
    infos = list(game.infos)
    info_map = {i: n for n, i in enumerate(infos)}
    nodes = sorted(game.nodes)
    node_map = {n: j for j, n in enumerate(nodes)}
    lines = ['FOGCFR1', f'{len(nodes)} {len(infos)} {len(game.roots)}']
    lines += [f'{int(game.infos[i][0])} {len(game.infos[i][1])}' for i in infos]
    for n in nodes:
        row = game.nodes[n]
        children = row['children']
        i = info_map[str(row['info'])] if children else -1
        value = 0. if children else row['whiteValue']
        lines.append(' '.join(map(str, [i, len(children), repr(value), *[node_map[c] for c in children]])))
    lines += [f'{node_map[n]} {w!r}' for n, w in zip(game.roots, game.weights)]
    return '\n'.join(lines) + '\n'


def flatten(game, profile):
    return [v for i, (_, keys) in game.infos.items() for v in profile.get(i, [0.] * len(keys))]


def unflatten(game, flat):
    assert len(flat) == sum(len(k) for _, k in game.infos.values())
    out = {}
    cursor = 0
    for i, (_, keys) in game.infos.items():
        out[i] = flat[cursor:cursor+len(keys)]
        cursor += len(keys)
    return out


class Native:
    def __init__(self, game, output, binary):
        self.game, self.output, self.binary = game, output, binary
        output.mkdir(exist_ok=False)
        self.graph = output/'graph.txt'
        self.graph.write_text(graph_text(game))
        save(output/'mapping.json', dict(infos=list(game.infos), nodes=sorted(game.nodes),
                                       roots=game.roots, weights=game.weights))

    def call(self, label, mode, sampled, seed, *args, expected=0):
        target = self.output/(label+'.json')
        command = [str(self.binary), str(self.graph), str(target), mode, str(int(sampled)), str(seed), *map(str,args)]
        started = time.perf_counter()
        with (self.output/(label+'.stdout')).open('x') as stdout, (self.output/(label+'.stderr')).open('x') as stderr:
            proc = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=120)
        save(self.output/(label+'.execution.json'), dict(command=command, returncode=proc.returncode,
             wallSeconds=time.perf_counter()-started, cpus=sorted(__import__('os').sched_getaffinity(0))))
        assert proc.returncode == expected, (label, proc.returncode)
        if expected: return None
        return json.loads(target.read_text())

    def batch(self, label, sampled, requests):
        lines = [str(len(requests))]
        for side, k, q, pure, profile in requests:
            lines.append(' '.join(map(str, [int(side), k, repr(q),
                *[pure.get(i,-1) for i in self.game.infos], *map(repr,flatten(self.game,profile))])))
        spec = self.output/(label+'.txt')
        spec.write_text('\n'.join(lines)+'\n')
        return self.call(label, 'delta_batch', sampled, 0, spec)

    def train(self, label, sampled, seed, mode, targets, instrument=False):
        result = self.call(label, mode, sampled, seed, int(instrument), *targets)
        started = time.perf_counter()
        for point in result['points']:
            profile = unflatten(self.game, point['profile'])
            point['gap'] = self.game.gap(profile)
            point['whiteValue'] = self.game.value(profile)
            assert point['playerPasses'] == [point['rounds']] * 2
            assert all(math.isfinite(x) and x >= 0 for x in point['profile'])
            for probs in profile.values(): assert abs(sum(probs)-1.) < 1e-10
            if mode == 'work':
                maximum = 2 * max(self.game.root_sizes if sampled else [len(self.game.nodes)])
                assert point['target'] <= point['visits'] < point['target'] + maximum
            else:
                assert point['solveSeconds'] >= point['target']
            if not sampled: assert point['visits'] == 2 * len(self.game.nodes) * point['rounds']
        result.update(label=label, mode=mode, auditSeconds=time.perf_counter()-started)
        return result


def profiles(game, seed, saved=False):
    rng = random.Random(seed)
    ps = [game.uniform(), {i: [float(a == 0) for a in range(len(keys))] for i, (_,keys) in game.infos.items()}]
    p = {}
    for i, (_, keys) in game.infos.items():
        row = [rng.random()+.01 for _ in keys]
        p[i] = [x/sum(row) for x in row]
    ps.append(p)
    if saved: ps.append(game.saved_profile())
    return ps


def arithmetic(native, seed, exhaustive=False, saved=False):
    game = native.game
    ps = profiles(game, seed, saved)
    dense_requests = [(side,-1,1.,{},p) for p in ps for side in (True,False)]
    dense_rows = native.batch('dense-oracle', False, dense_requests)
    max_error = 0.
    for (side, _, _, _, p), row in zip(dense_requests,dense_rows):
        dr, da = path_oracle(game,p,side)
        max_error = max(max_error, distance(dr,unflatten(game,row['regretDelta'])),
                        distance(da,unflatten(game,row['averageDelta'])))
        assert row['visits'] == len(game.nodes)
    sampled_requests, expected_rows, groups = [], [], []
    rng = random.Random(seed+1)
    for profile in ps:
        for side in (True,False):
            infos = [i for i,(o,_) in game.infos.items() if o != side]
            choices = [[a for a,v in enumerate(profile[i]) if v>0] for i in infos]
            q = [(k+1)/sum(range(1,len(game.roots)+1)) for k in range(len(game.roots))]
            start = len(sampled_requests)
            mass = []
            if exhaustive:
                policies = [dict(zip(infos,actions)) for actions in itertools.product(*choices)]
            else:
                policies = [{i:rng.choices(range(len(profile[i])),profile[i])[0] for i in infos} for _ in range(2)]
            for pure in policies:
                prob = math.prod(profile[i][a] for i,a in pure.items()) if exhaustive else 0.
                for k, chance in enumerate(q):
                    dr, da, visits = sampled_deltas(game,profile,side,k,chance,pure=pure)
                    sampled_requests.append((side,k,chance,pure,profile))
                    expected_rows.append((dr,da,visits))
                    mass.append(prob*chance)
            groups.append((start,len(sampled_requests),mass,profile,side))
    rows = native.batch('sampled-oracle',True,sampled_requests)
    assert len(rows) == len(expected_rows)
    for row,(dr,da,visits) in zip(rows,expected_rows):
        max_error=max(max_error,distance(dr,unflatten(game,row['regretDelta'])),
                      distance(da,unflatten(game,row['averageDelta'])))
        assert row['visits'] == visits
    if exhaustive:
        for begin,end,masses,p,side in groups:
            assert abs(sum(masses)-1.)<1e-10
            er=[0.]*len(rows[0]['regretDelta']);ea=er[:]
            for row,prob in zip(rows[begin:end],masses):
                for j,v in enumerate(row['regretDelta']):er[j]+=prob*v
                for j,v in enumerate(row['averageDelta']):ea[j]+=prob*v
            rr,ra=path_oracle(game,p,side)
            max_error=max(max_error,distance(rr,unflatten(game,er)),distance(ra,unflatten(game,ea)))
    assert max_error < 1e-9,max_error
    return dict(passed=True,maxError=max_error,densePasses=len(dense_rows),sampledPasses=len(rows),
                exhaustiveExpectation=exhaustive,independentPathOracle=True,exactVisitCounts=True)


def trajectory(native, seed, sampled, rounds):
    game=native.game;rng=random.Random(seed)
    regret={i:[0.]*len(keys) for i,(_,keys) in game.infos.items()}
    average={i:[0.]*len(keys) for i,(_,keys) in game.infos.items()}
    schedule=[]; expected=[];visits=0
    for _ in range(rounds):
        for side in (True,False):
            profile={i:regret_policy(r) for i,r in regret.items()}
            k=rng.choices(range(len(game.roots)),game.weights)[0] if sampled else -1
            q=game.weights[k] if sampled else 1.
            pure={i:rng.choices(range(len(profile[i])),profile[i])[0] for i,(o,_) in game.infos.items() if o!=side}
            dr,da,n=sampled_deltas(game,profile,side,k,q,pure=pure) if sampled else dense_deltas(game,profile,side)
            for target,delta in ((regret,dr),(average,da)):
                for i,row in delta.items():
                    for a,v in enumerate(row):target[i][a]+=v
            visits+=n
            avg={i:[v/sum(row) for v in row] if sum(row) else [1/len(row)]*len(row) for i,row in average.items()}
            expected.append(dict(regretDelta=flatten(game,dr),averageDelta=flatten(game,da),
                regret=flatten(game,regret),average=flatten(game,average),profile=flatten(game,avg),visits=visits))
            schedule.append(' '.join(map(str,[int(side),k,repr(q),*[pure.get(i,-1) for i in game.infos]])))
    label='trajectory-'+('sampled' if sampled else 'dense')
    spec=native.output/(label+'.txt');spec.write_text(str(len(schedule))+'\n'+'\n'.join(schedule)+'\n')
    save(native.output/(label+'-expected.json'),expected)
    actual=native.call(label,'trajectory',sampled,seed,spec)
    assert len(actual)==len(expected)
    error=0.
    for got,want in zip(actual,expected):
        assert got['visits']==want['visits']
        for key in ['regretDelta','averageDelta','regret','average','profile']:
            assert len(got[key])==len(want[key]);error=max(error,max(abs(a-b) for a,b in zip(got[key],want[key])))
    assert error<1e-8,error
    return dict(passed=True,passes=len(schedule),maxError=error,explicitSampleSchedule=True)


def contracts(plan, output, binary):
    games=[Game(kuhn.tree()),Game(kuhn.tree(),range(1,7)),Game(hidden_actions_tree())]
    audits=[]
    for index,game in enumerate(games):
        native=Native(game,output/f'fixture-{index}',binary)
        ar=arithmetic(native,plan['contractSeed']+index,exhaustive=True)
        trajectories=[trajectory(native,plan['contractSeed']+10+index,s,plan['trajectoryRounds']) for s in (False,True)]
        audits.append(dict(arithmetic=ar,trajectories=trajectories))
    game=games[0];native=Native(game,output/'convergence',binary)
    eq=kuhn.equilibrium(game);assert abs(game.value(eq)+1/18)<1e-12 and game.gap(eq)<1e-12
    runs=[native.train('dense',False,plan['contractSeed'],'work',[len(game.nodes)*plan['kuhnPasses']])]
    runs += [native.train(f'sampled-{j}',True,seed,'work',[len(game.nodes)*plan['kuhnPasses']]) for j,seed in enumerate(plan['toySeeds'])]
    passed=all(r['points'][-1]['gap']<=plan['maxKuhnGap'] and abs(r['points'][-1]['whiteValue']+1/18)<=plan['maxKuhnValueError'] for r in runs)
    # Negative input controls are run in the native parser, before training.
    base=graph_text(games[2]).splitlines();ni=len(games[2].infos)
    bads={}
    b=base[:];parts=b[2+ni].split();parts[3]=parts[-1]='0';b[2+ni]=' '.join(parts);bads['cycle']=b
    b=base[:];parts=b[2+ni].split();parts[1]='1';b[2+ni]=' '.join(parts[:4]);bads['action-shape']=b
    # Alias two distinct own histories: W tail after action 1 -> tail after action 0.
    b=base[:];infos=list(games[2].infos);i0=infos.index('W:after-own-0');i1=infos.index('W:after-own-1')
    for j in range(2+ni,2+ni+len(games[2].nodes)):
        parts=b[j].split()
        if int(parts[0])==i1:parts[0]=str(i0);b[j]=' '.join(parts)
    bads['recall']=b
    negative=[]
    for label,lines in bads.items():
        folder=output/('invalid-'+label);n=Native(games[2],folder,binary);n.graph.write_text('\n'.join(lines)+'\n')
        n.call('rejected','work',False,0,0,1,expected=2);negative.append(label)
    save(output/'result.json',dict(passed=passed,audits=audits,runs=runs,negativeControls=negative,
                                  binary=str(binary),peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    assert passed,'Native convergence gate failed'


def case(plan,index,output,binary):
    spec=plan['cases'][index];raw=json.loads((ROOT/spec['tree']).read_text());game=Game(raw,[1.]*len(raw['roots']))
    native=Native(game,output/'native',binary);audit=arithmetic(native,spec['seeds'][0],saved=True)
    modes=['work','time'] if index%2==0 else ['time','work'];runs=[]
    for mode in modes:
        for pair,seed in enumerate(spec['seeds']):
            for sampled in ([False,True] if (index+pair)%2==0 else [True,False]):
                label=f'{mode}-{pair}-'+('sampled' if sampled else 'dense')
                targets=[len(game.nodes)*n for n in plan['workPasses']] if mode=='work' else plan['seconds']
                run=native.train(label,sampled,seed,mode,targets)
                run.update(pair=pair,sequence=len(runs));runs.append(run)
                save(output/(label+'-metrics.json'),run)
    # Separate instrumented work runs never enter the throughput/usefulness gate.
    instruments=[native.train('profile-'+('sampled' if s else 'dense'),s,spec['instrumentSeed'],
                 'work',[len(game.nodes)*plan['instrumentPasses']],True) for s in (False,True)]
    save(output/'result.json',dict(passed=True,index=index,arithmetic=audit,nodes=len(game.nodes),
         rootSizes=game.root_sizes,roots=len(game.roots),informationSets=len(game.infos),runs=runs,
         instrumented=instruments,perfectRecall=True,uniformChanceSurrogate=True,
         peakRssKiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--binary',type=Path,required=True);ap.add_argument('--index',type=int);ap.add_argument('--contracts',action='store_true')
    a=ap.parse_args();plan=json.loads(a.plan.read_text());resource.setrlimit(resource.RLIMIT_AS,(plan['resources']['workerMemoryGiB']*1024**3,)*2)
    if a.contracts:contracts(plan,a.output,a.binary.resolve())
    else:case(plan,a.index,a.output,a.binary.resolve())


if __name__=='__main__':main()
