"""Seal large, pre-compression, private midgame updates before fitting."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
STUDY = 'sketch5-v7-parent-priority-2026-11-23-v1'
NATIVE = 'results/sketch5-v7-exact-belief-200-2026-11-23-v1/sources/belief.cpp'


def key(value):
    return sha256(str(value).encode()).hexdigest()


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def collect(job, stage, focal, allowed):
    by_opening = defaultdict(list)
    for path in sorted((ROOT/'results'/job/stage).glob('*/spec.json')):
        spec = json.loads(path.read_bytes())
        if focal and (spec['arm']!='ordinary' or spec['opponent'] not in allowed):
            continue
        side = spec['color'] if focal else ('black' if spec['color']=='white' else 'white')
        with gzip.open(path.with_name(side+'.jsonl.gz'),'rt') as f:
            turns=list(map(json.loads,f))
        options=[]
        for i in range(15,min(55,len(turns)-2)):
            before,at,after=turns[i-1:i+2]
            if (before.get('positions',0)>=65536 and before.get('overflowUpdates')==0
                and all(t.get('decisionSource')=='search' and t.get('reserveAttempts')==0 for t in (before,at,after))):
                options.append(i)
        if not options:continue
        # Choose the largest prior pool in the game, without querying outcomes or current support.
        i=max(options,key=lambda x:turns[x-1]['positions'])
        folder=str(path.parent.relative_to(ROOT))
        by_opening[tuple(spec['opening'])].append(dict(folder=folder,side=side,turn=i+1,
                seed=spec[side+'Seed'],opponent=spec['opponent'] if focal else spec['arm'],
                priorPositions=turns[i-1]['positions'],expected=turns[i]['positions'],expectedNext=turns[i+1]['positions'],
                historicalSeconds=turns[i]['beliefSeconds'],replaySha=file_hash(path.with_name('replay.json.gz')),
                specSha=file_hash(path),traceSha=file_hash(path.with_name(side+'.jsonl.gz'))))
    return by_opening


def choose(groups,limit,seen):
    selected=[]
    for opening in sorted(groups,key=lambda k:key(('split-v1',k))):
        if opening in seen:continue
        candidates=groups[opening]
        case=min(candidates,key=lambda c:key(('representative-v1',c['folder'])))
        selected.append(dict(case,opening=list(opening)))
        seen.add(opening)
        if len(selected)==limit:break
    assert len(selected)==limit,(len(selected),limit)
    return selected


def main():
    train=collect('sketch5-v7-exact-belief-200-2026-11-23-v1','match',False,None)
    native=collect('sketch5-v7-cap16-search2-2026-11-23-v1','duel',False,None)
    transfer=defaultdict(list)
    for field in ('obscuro-response','hidden-reply'):
        for k,v in collect('sketch5-v7-'+field+'-field-2026-11-23-v1','match',True,{'misty','greedy'}).items():
            transfer[k].extend(v)
    seen=set()
    greedy={k:[c for c in v if c['opponent']=='greedy'] for k,v in transfer.items()}
    panel=choose({k:v for k,v in greedy.items() if v},3,seen)
    panel+=choose(transfer,9,seen)
    test=choose(native,14,seen)
    fit=choose(train,40,seen)
    validation=choose(train,8,seen)
    cohorts=dict(train=fit,validation=validation,native=test,otherFamilies=panel)
    names=['benchmarks/v7_parent_priority/'+n for n in ('register.py','probe.cpp','study.py')]
    names+=['benchmarks/v7_belief_tail/engine_study.py','benchmarks/compute_slot.py']
    plan=dict(id=STUDY,output='results/'+STUDY,native=NATIVE,cohorts=cohorts,
        hashes={n:file_hash(ROOT/n) for n in names},remoteHashes={NATIVE:file_hash(ROOT/NATIVE)},
        hypothesis='Rank compatible predecessor boards by their ability to explain the current and next private observation. Spend expensive enumeration first on likely surviving histories while retaining a uniform exploration floor.',
        label='From each training origin uniformly stratify up to 1,024 parent boards. Positive iff at least one legal continuation matches the new private observation AND the recorded own move, resulting private observation and following opponent observation. Exact rules determine the label. The scorer sees only the parent and private history through the current observation.',
        model='One game-balanced CART classifier, Gini splits, maximum 5 levels, >=192 sampled rows per leaf. Beta(1,1) smoothing. No hyperparameter search. Fit only on the 40 training openings. Audit validation Brier score vs constant training prevalence; no fitting after validation.',
        decisions='One draw from each quartet of native predecessor states. Full reference, uniform one in four, private discrepancy heuristic one in four, and learned survival one in four. Use common random draws. With probability 1/4 use uniform weights, otherwise normalize positive model/heuristic weights inside the quartet. No hard rejection by a model. If the first pass finds zero children, restart once using all original parents. If depleted on the following turn, count it; no oracle rescue.',
        metrics='Compare terminal placement of every piece at this and the next decision, plus real enemy king square jointly with its side attack map within one square of our king. Referee data used only for scoring after parent selection. Count real sampled parents, generated children, active states, recovery attempts and clock incl. selection, copying sampled boards and exact filtering. Time the following turn separately. Full stages must match live archived position counts. Paired opening-family bootstrap 10,000 draws, equally weighted.',
        gate='Requires validation Brier better than constant; pooled current update seconds <=65% of full; no additional empty next turns vs full; follow-up true placement within five percentage points of full; paired 95% lower bound for follow-up placement improvement vs same-budget uniform above zero, direction positive on held-out opponents; no worse current tactical profile coverage than uniform. Failure stops this pilot before live games. Offline validation qualifies a subsequent fresh strength test only.',
        resources='Sketch5 only, max 16 distinct physical cores, <=6 GiB address space per worker, 48 GiB available host memory reserve, one worker per case, one model; private pre-compression turns 16-55 with at least 65536 boards on previous turn and two later recorded decisions. Choose one case per disjoint four-ply opening. 40 train, 8 validation, 14 native configurations and 12 independent-family opponents.',seed=348910775)
    out=ROOT/'benchmarks/plans'/(STUDY+'.json');body=json.dumps(plan,indent=2)+'\n'
    if out.exists():assert body==out.read_text()
    else:out.write_text(body)
    print({k:(len(v),dict(Counter(c['opponent'] for c in v))) for k,v in cohorts.items()})

if __name__=='__main__':main()
