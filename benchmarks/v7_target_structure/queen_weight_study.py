"""Refine clones of a finished native search after reallocating its group priors."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
from zipfile import ZipFile

from benchmarks.v7_target_structure import queen_root_probe as probe

ID = 'local-v7-queen-weight-forks-2026-11-27-v1'
PLAN = probe.PLAN.with_name(ID+'.json')
OUT = probe.ROOT/'results'/ID
HEADER = Path(__file__).with_name('queen_weight.hpp')
ARMS = ('ordinary','queen','placebo')


def register():
    parent = json.loads(probe.PLAN.read_bytes())
    pins = dict(parent['pins'])
    for f in (Path(__file__).resolve(),HEADER,probe.PLAN,probe.OUT/'timed-prior-review.json'):
        pins[str(f.relative_to(probe.ROOT))] = probe.digest(f)
    probe.write(PLAN,dict(id=ID, pins=pins, seeds=[3467000001+2048*j for j in range(48)],
              paritySeeds=[3468000001,3468002049], bootstrapSeed=3468000981,
              fixture='1.c3 d5 2.Qa4; Black private inputs from the native release probe, with native opening choice recorded before feeding d5. Both native decisions receive a 180s bank. All main seeds use ordinary timed parallel search. New research-only code executes after publication of the native choice inside the worker, with the native expansion threads joined.',
              design='One in-memory snapshot per seed of the finished decision. Restore the same nodes, leaves, information-set regrets, gadget, histories, random-generator state and search work for each arm. Use 512 extra solver passes, frozen expansion and no engine evaluations. Ordinary and identical repeat leave the prior unchanged. Two active arms use the same donor vector, removing 0.03 of total prior proportionally from groups other than the two recipients, giving all of it to either the queen group or a placebo group. Require a single group with a positive queen chance. Placebo requires a positive actual-history chance, no queen, and neither Nf6 nor c5 immediately loses the king on any of its actual-history roots. Minimize absolute group-prior difference plus absolute actual-history chance difference, break ties by native group index. This changes a whole opponent-information group including its off-path roots. Report received actual-layer mass, coverage, exclusion reasons, node visits and full policies. Native output must equal the fixed-work control in two independent parity fixtures; exact repeat required for every included origin.',
              gate='Primary endpoint is the difference in the proportion of selected replies that prevent an immediate king capture between queen and placebo over all 48 fresh seeds, including zeros for excluded reads. Require at least 36 included origins, at least four net additional defenses and a positive lower 95% paired seed bootstrap bound. Report ordinary extension, change to safe-policy mass, originally unsafe, and natural d5 subsets separately. Diagnostic only, limited to the finished tree, one dose, one fixture and equal additional solver updates. Stop on a worker, input, accounting or exact-sham error. No trace rerolls or strength games.',
              clock='Local Mac. Two independent native decisions at a time. No clock cutoff on the intervention.'))


def build():
    src=OUT/'native'
    src.mkdir()
    with ZipFile(probe.ZIP) as archive:
        for name in archive.namelist():
            path=Path(name)
            if path.parent==Path('native') and path.suffix in ('.inc','.hpp','.cpp'):
                with archive.open(name) as original,(src/path.name).open('xb') as target:
                    shutil.copyfileobj(original,target)
    shutil.copyfile(HEADER,src/HEADER.name)
    f=src/'search.hpp'
    t=f.read_text()
    t=probe.replace(t,'inline double value_visit(', 'inline thread_local bool mass_probe_enabled=false;\ninline thread_local uint64_t mass_probe_visits=0;\ninline double value_visit(')
    t=probe.replace(t,'return value_visit(node,deadline,visited);','double answer=value_visit(node,deadline,visited); if(mass_probe_enabled)mass_probe_visits+=visited; return answer;')
    t=probe.replace(t,'for(auto& entry:accum){','if(mass_probe_enabled) mass_probe_visits+=visited;\n    for(auto& entry:accum){')
    f.write_text(t)
    f=src/'brain.cpp'
    t=probe.replace(f.read_text(),'using namespace obscuro;', '#include "queen_weight.hpp"\nusing namespace obscuro;')
    marker='choice=uci(result.first);m=std::move(result.second);'
    t=probe.replace(t,marker,marker+'\n if(!prefix && seq==2 && !side) m.fields["weightFork"]=queen_weight::run(*bot->search,bot->history).json();')
    f.write_text(t)
    binary=OUT/'reader'
    subprocess.run(['c++','-std=c++17','-O3','-pthread',f,'-o',binary],check=True)
    return binary


def analyze(rows,safe,seed):
    scores={}
    for arm in ('native',*ARMS):
        safe_probs=[]; picks=[]
        for r in rows:
            fork=r['fork']
            if arm=='native' or 'excluded' in fork:
                choice=r['native']; policy=r['nativePolicy']
            else:
                choice=fork[arm]['choice']; policy=fork[arm]['policy']
            picks.append(int(choice in safe))
            safe_probs.append(sum(v for a,v in policy.items() if a in safe))
        scores[arm]=dict(defended=sum(picks),meanSafeProbability=statistics.mean(safe_probs),picks=picks)
    diff=[a-b for a,b in zip(scores['queen']['picks'],scores['placebo']['picks'],strict=True)]
    rng=random.Random(seed)
    boot=sorted(statistics.mean(rng.choices(diff,k=len(diff))) for _ in range(10000))
    for s in scores.values():
        del s['picks']
    return dict(origins=len(rows),included=sum('excluded' not in r['fork'] for r in rows),arms=scores,
                gains=diff.count(1),costs=diff.count(-1),paired95=[boot[249],boot[9749]])


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(probe.digest(probe.ROOT/f)==h for f,h in p['pins'].items())
    parent=json.loads(probe.PLAN.read_bytes())
    safe=set(json.loads(probe.DIAGONAL.read_bytes())['coverage']['trueBoardDefenses'])
    OUT.mkdir(exist_ok=False)
    binary=build()
    os.environ.update(probe.scorer_env(probe.ROOT,sys.executable),FOW_PRIOR_MODEL=str(probe.ROOT/parent['model']),
                      OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    for seed in p['paritySeeds']:
        reference=probe.query(parent,probe.ROOT/parent['brain'],seed,4)
        patched=probe.query(parent,binary,seed,4)
        for a,b in zip(reference,patched,strict=True):
            for k in ('choice','strategy','positions','rootWorlds','expansions','iterations'):
                assert a[k]==b[k],(seed,k)
    probe.write(OUT/'qualification.json',dict(fixedWorkParity=len(p['paritySeeds']),binary=probe.digest(binary)))
    def measure(seed):
        a,b=probe.query(parent,binary,seed,0)
        fork=b['weightFork']
        if 'excluded' not in fork:
            assert fork['repeat']==fork['ordinary']
            assert fork['queen']['queenShare']>fork['ordinary']['queenShare']
            for arm in ARMS:
                assert fork[arm]['passes']==512 and fork[arm]['visits']>0
                assert abs(sum(fork[arm]['policy'].values())-1)<1e-7
                assert fork[arm]['policy'][fork[arm]['choice']]>0
        record=dict(seed=seed,opening=a['choice'],native=b['choice'],nativePolicy=b['strategy'],fork=fork)
        probe.write(OUT/f'{seed}.json',record)
        return record
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(measure,p['seeds']))
    r=analyze(rows,safe,p['bootstrapSeed'])
    r['qualifies']=r['included']>=36 and r['gains']-r['costs']>=4 and r['paired95'][0]>0
    for key,subset in [('naturalD5',[x for x in rows if x['opening']=='d7d5']),
                       ('originallyUnsafe',[x for x in rows if x['native'] not in safe])]:
        r[key]=analyze(subset,safe,p['bootstrapSeed']+1) if subset else None
    probe.write(OUT/'result.json',r)


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with probe.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
