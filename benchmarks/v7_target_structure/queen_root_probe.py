"""Read the defender's own search after its decision on the hidden Qa4 line."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack.local_check import ROOT, Worker, compute_slot, digest, scorer_env, wire, write
from benchmarks.v7_opening_best_response.attack_lines import Line
from benchmarks.v7_opening_best_response.certified_queen_prefix import PLAN as PARENT, ZIP

ID='local-v7-black-queen-root-probe-2026-11-27-v1'
PLAN=PARENT.with_name(ID+'.json')
OUT=ROOT/'results'/ID
DIAGONAL=ROOT/'results/local-v7-short-attack-best-response-2026-11-27-v1/queen-diagonal-review.json'

# This runs after the frozen choice and only on Black's second decision.
READOUT='''
                        if (!prefix && seq==2 && !bot->search->me) {
                            const auto& search=*bot->search;
                            const auto queen=[](const State& b){
                                return (b.colors[true] & b.pieces[4] & bit(24))!=0;
                            };
                            int belief_count=0, roots=0, fresh=0, terminal_loss=0;
                            double prior=0., all_prior=0., reaches=0., all_reaches=0.;
                            for (const auto& b:bot->belief.states) belief_count+=queen(b);
                            for (const auto& g:search.groups) for (size_t i=0;i<g.roots.size();++i) {
                                const auto& r=g.roots[i];
                                const auto& n=r.node;
                                if (n->histories[search.me]!=bot->history) continue;
                                all_prior+=g.prior*g.chance[i];
                                all_reaches+=g.reach*g.chance[i];
                                if (!queen(n->board)) continue;
                                ++roots;
                                fresh+=r.fresh;
                                prior+=g.prior*g.chance[i];
                                reaches+=g.reach*g.chance[i];
                                if (n->info!=search.actual || n->children.size()!=n->info->actions.size()) continue;
                                for (size_t a=0;a<n->info->actions.size();++a) {
                                    if (uci(n->info->actions[a])==choice && n->children[a]->terminal
                                        && n->children[a]->value<0) ++terminal_loss;
                                }
                            }
                            m.set("queenBeliefEntries",belief_count);
                            m.set("queenRoots",roots);m.set("queenFreshRoots",fresh);
                            m.set("queenPrior",prior);m.set("allPrior",all_prior);
                            m.set("queenReach",reaches);m.set("allReach",all_reaches);
                            m.set("queenChosenTerminalLosses",terminal_loss);
                        }
'''


def register():
    p=json.loads(PARENT.read_bytes())
    pins=dict(p['pins'])
    for f in (PARENT, DIAGONAL, Path(__file__).resolve(), ROOT/'benchmarks/v5_deadline_reserve/player.py'):
        pins[str(f.relative_to(ROOT))]=digest(f)
    write(PLAN,{k:p[k] for k in ('brain','engine','model')} | dict(id=ID,pins=pins,
        seeds=[3437100001+2048*i for i in range(24)], paritySeeds=[3437800007,3437800011],
        design='Diagnostic only. At 24 fresh Black seeds, replay exactly the private inputs for 1.c3 d5 2.Qa4 at four fixed solver rounds and again at ordinary timing. Feed the real previous action d5 even if Black preferred another move. Count natural d5 separately. Black receives only its own observations, actual previous action and bank. Hold its input bank at 180 seconds at both decisions for every query. Use two lanes. Stop on worker, board or parity errors. No terminal match points.',
        measurement='After committing the native reply count the a4 white queen in Black’s belief and in actual-history roots. Record fresh and carried representations, prior and reach mass (denominators separately), and the selected move’s evaluated immediate terminal losses there. Classify unsafe replies by absent vs represented threat and represented terminal child. Mixed results support multiple mechanisms. Data are descriptive, including when a safe action was chosen on a missing threat. No causal inference from this association.'))


def query(p, brain, seed, rounds):
    line=Line.start()
    for action in ('c2c3','d7d5','d1a4'):
        line=line.play(action)
    args=SimpleNamespace(brain=str(brain),engine=str(ROOT/p['engine']),seed=seed,rounds=rounds)
    rows=[]
    with closing(Worker(args,'candidate','b')) as worker:
        for seq,prev in [(1,'-'),(2,'d7d5')]:
            end=time.monotonic()+175
            worker.send(wire(seq,prev,'-',180.,end,line.views[1][2*seq-2:2*seq]))
            row=worker.read(end+4)
            assert row and row['seq']==seq and row['choice']!='-'
            rows.append(row)
    return rows


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    src=OUT/'sources'
    src.mkdir()
    with ZipFile(ZIP) as archive:
        for item in archive.namelist():
            path=Path(item)
            if path.parent==Path('native') and path.suffix in ('.hpp','.cpp','.inc'):
                with archive.open(item) as original,(src/path.name).open('xb') as target:
                    shutil.copyfileobj(original,target)
    main=src/'brain.cpp'
    marker='choice=uci(result.first);m=std::move(result.second);'
    main.write_text(replace(main.read_text(),marker,marker+READOUT))
    binary=OUT/'reader'
    subprocess.run(['c++','-std=c++17','-O3','-pthread',main,'-o',binary],check=True)
    os.environ.update(scorer_env(ROOT,sys.executable), FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    for seed in p['paritySeeds']:
        ordinary=query(p,ROOT/p['brain'],seed,4)
        read=query(p,binary,seed,4)
        for a,b in zip(ordinary,read,strict=True):
            for k in ('choice','strategy','iterations','expansions','rootWorlds','positions'):
                assert a[k]==b[k],(seed,k,a[k],b[k])
    safe=set(json.loads(DIAGONAL.read_bytes())['coverage']['trueBoardDefenses'])
    def test(spec):
        seed,rounds=spec
        a,b=query(p,binary,seed,rounds)
        assert 0<=b['queenRoots']<=b['rootWorlds'] and 0<b['queenBeliefEntries']<=b['positions']
        assert 0<=b['queenChosenTerminalLosses']<=b['queenRoots']
        unsafe=b['choice'] not in safe
        assert unsafe or b['queenChosenTerminalLosses']==0
        row=dict(seed=seed,rounds=rounds,opening=a['choice'],unsafe=unsafe,decision=b)
        write(OUT/f'{seed}-{rounds}.json',row)
        return row
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(test,((seed,r) for seed in p['seeds'] for r in (4,0))))
    counts={}
    for rounds in (4,0):
        group=[r for r in rows if r['rounds']==rounds]
        for start,filtered in [('all',group),('naturalD5',[r for r in group if r['opening']=='d7d5'])]:
            c=Counter()
            for r in filtered:
                b=r['decision']
                condition='safe' if not r['unsafe'] else 'unsafe'
                seen='missing' if b['queenRoots']==0 else 'represented'
                c[condition+'-'+seen]+=1
                if b['queenChosenTerminalLosses']>0:
                    c['recognizedTerminalLossAndChoseIt']+=1
            counts[f'{rounds}/{start}']=dict(c)
    write(OUT/'result.json',dict(counts=counts,queries=len(rows),parityPassed=True,readerSha256=digest(binary)))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
