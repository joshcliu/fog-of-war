"""Fixed-work search on every eligible sealed one-step private support."""
import argparse
from dataclasses import asdict
import gzip
import json
import math
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def prepare(plan, out):
    import chess
    from referee import FowBoard, observation, fow_moves
    from research.move_prior.private import Stream
    source = read(ROOT/plan['forecastPlan']); base = ROOT/source['output']
    scores = {(r['stream'],r['id']):r for r in read(base/'score/records.json')}
    cases = []; exclusions = []; seen = 0
    for spec, seal in zip(source['streams'], read(base/'predict/sealed.json')['streams'], strict=True):
        path = base/'predict'/seal['file']; assert sha(path) == seal['sha256']
        with gzip.open(path, 'rt') as f:
            predictions = json.load(f)
        inputs = read(ROOT/spec['queries']); targets = read(ROOT/spec['targets'])
        own = {q['decisionPly']: q['ownMove'] for q in inputs}
        for inp, saved, target in zip(inputs, predictions, targets, strict=True):
            seen += 1; key = spec['id']+'/'+inp['id']; score = scores[spec['id'],inp['id']]
            assert inp['id'] == saved['id'] == target['id']
            if target['censored']:
                exclusions.append(dict(id=key, reason='censored')); continue
            pred = saved['prediction']; assert pred['supported'] and score['represented']
            states = {fen:s for fen,s in pred['states'].items() if s['label']==target['observation']}
            if len(states) <= 32:
                exclusions.append(dict(id=key, reason='at most32conditional states', states=len(states))); continue
            worlds = sorted(states); n = len(worlds); names = ('distinct','uniform_actions','native')
            totals = {k:sum(s['mass'][k] for s in states.values()) for k in names}
            weights = [.5/n + .5*sum(score['weightsAfter'][k]*states[f]['mass'][k]/totals[k] for k in names)
                       for f in worlds]
            assert min(weights) >= .5/n-1e-12 and abs(sum(weights)-1) < 1e-9
            observations = inp['observations'] + [target['observation']]
            endpoint = inp['decisionPly']+2; assert len(observations) == endpoint+1
            own_moves = {str(p):m for p,m in own.items() if p < endpoint}
            stream = Stream(inp['color']=='white'); view = None
            for ply, text in enumerate(observations):
                view = stream.observe(text)
                if view is not None and ply < endpoint:
                    stream.record(own_moves[str(ply)])
            assert view is not None
            for fen in worlds:
                board = FowBoard(fen)
                assert board.turn == stream.side and observation(board,stream.side)==observations[-1]
                assert sorted(m.uci() for m in fow_moves(board)) == list(view.moves)
            index = len(cases); name = f'case-{index:03d}.json'
            fixture = dict(id=key, side=inp['color'], ply=endpoint, observations=observations,
                ownMoves=own_moves, worlds=worlds, weights=weights, legal=list(view.moves),
                supportKind='one-step forecast support, not full main belief',
                sourceInputDigest=saved['privateInputDigest'])
            save(out/name, fixture)
            cases.append(dict(index=index, id=key, file=name, sha256=sha(out/name),
                style=spec['style'], game=spec['game'], side=inp['color'], ply=endpoint, worlds=n))
    assert seen==197 and len(cases)==91 and len(exclusions)==106
    # Use the first chronological eligible middlegame for cancellation, avoiding
    # book-only opening moves. This is an input-only rule, not outcome selection.
    preflight_index = next(c['index'] for c in cases if c['ply'] >= 20)
    save(out/'manifest.json', dict(cases=cases, exclusions=exclusions, inputs=seen,
        preflightIndex=preflight_index,
        neuralCalls=0, refereeTruthOpened=False, currentPrivateTargetsNowInputs=True))
    return dict(passed=True, cases=len(cases), exclusions=len(exclusions), initialInputs=seen)


def setup(plan):
    from benchmarks.private_move_prior.collection_wire_v2 import prepare as configure
    return configure(plan)


def probe(plan, index, mode, replica, output):
    setup(plan)
    from benchmarks.private_move_prior.search_probe import execute
    manifest = read(ROOT/plan['output']/'prepare/manifest.json')
    spec = manifest['cases'][index]; path = ROOT/plan['output']/'prepare'/spec['file']
    assert sha(path)==spec['sha256']
    if mode in ('flat','one','cancel'):
        root_seed, search_seed = plan['preflightRootSeed'], plan['preflightSearchSeed']
    elif replica is None:
        root_seed, search_seed = plan['preflightRootSeed'], plan['preflightSearchSeed']
    else:
        root_seed = plan['rootSeeds'][replica]+index*100
        search_seed = plan['searchSeeds'][replica]+index*100
    result = execute(plan, read(path), root_seed, search_seed, mode)
    save(output/'decision.json', result)
    return dict(passed=True, case=spec, mode=mode, replica=replica, decision=result)


def summary(plan, root):
    manifest = read(root/'prepare/manifest.json'); rows = []
    for case in manifest['cases']:
        comparisons = []
        for replica in range(2):
            u = read(root/f"probe-{case['index']:03d}-{replica}-uniform/decision.json")
            w = read(root/f"probe-{case['index']:03d}-{replica}-weighted/decision.json")
            assert u['selected'][:16] == w['selected'][:16]
            assert len(set(u['selected'])) == len(set(w['selected'])) == 32
            assert u['fixtureDigest'] == w['fixtureDigest'] and u['searchSeed'] == w['searchSeed']
            assert u['legal'] == w['legal'] and not u['error'] and not w['error']
            actions = set(u['policy']) | set(w['policy'])
            comparisons.append(dict(replica=replica, uniformMove=u['move'], weightedMove=w['move'],
                moveChanged=u['move']!=w['move'], rootOverlap=len(set(u['selected'])&set(w['selected'])),
                policyL1=sum(abs(u['policy'].get(a,0)-w['policy'].get(a,0)) for a in actions),
                uniformSeconds=u['seconds'], weightedSeconds=w['seconds'],
                uniformIterations=u['iterations'], weightedIterations=w['iterations']))
        rows.append(dict(case, replicas=comparisons, changedBoth=all(c['moveChanged'] for c in comparisons)))
    changed = sum(r['changedBoth'] for r in rows)
    return dict(passed=changed>=math.ceil(plan['minimumChangedFraction']*len(rows)),
        allSearchesComplete=True, cases=len(rows), decisions=4*len(rows), changedBothReplicates=changed,
        requiredChanged=math.ceil(plan['minimumChangedFraction']*len(rows)), records=rows,
        strengthEvidence=False, noImprovementClaim=True, defaultChanged=False,
        limitation='Changed decisions are not necessarily better; these are already reviewed developer contexts and prepared supports.')


def main():
    p=argparse.ArgumentParser(); p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--phase',choices=['prepare','probe']); p.add_argument('--mode')
    p.add_argument('--index',type=int); p.add_argument('--replica',type=int); p.add_argument('--output',type=Path)
    args=p.parse_args();plan=read(args.plan)
    assert plan['status']=='registered' and plan['purpose']=='prepared-private-search-impact'
    if args.phase:
        result=prepare(plan,args.output) if args.phase=='prepare' else probe(plan,args.index,args.mode,args.replica,args.output)
        save(args.output/'result.json',result);return
    with locked_job(args.plan) as job:
        job.env.update(PYTHONPATH=os.pathsep.join(map(str,[ROOT/plan['native'],ROOT/plan['source']/'src',ROOT,ROOT/'vendor/mit-starter'])),
                       OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='')
        assert read(ROOT/plan['priorReview'])['passed']
        base=[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve()]
        job.run('prepare',[*base,'--phase','prepare','--output',job.out/'prepare'],120)
        from benchmarks.private_move_prior.search_probe import fingerprint
        preflight_index=read(job.out/'prepare/manifest.json')['preflightIndex']
        preflight={}
        for mode in ('uniform','flat','one','cancel'):
            name='preflight-'+mode
            folder=job.run(name,[*base,'--phase','probe','--index',preflight_index,'--mode',mode,'--output',job.out/name],60)
            preflight[mode]=read(folder/'decision.json')
        assert fingerprint(preflight['uniform'])==fingerprint(preflight['flat']), 'Uniform-prior parity failed'
        assert fingerprint(preflight['one'])==fingerprint(preflight['cancel']), 'Completed-policy cancellation changed result'
        assert preflight['cancel']['interrupted']
        save(job.out/'preflight-gate.json',dict(passed=True,uniformPriorParity=True,completedPolicyRetained=True,
            exactPrivateActions=True,defaultBotModified=False))
        cases=read(job.out/'prepare/manifest.json')['cases'];done=0
        for case in cases:
            for replica in range(2):
                order=('uniform','weighted') if (case['index']+replica)%2==0 else ('weighted','uniform')
                for mode in order:
                    name=f"probe-{case['index']:03d}-{replica}-{mode}"
                    folder=job.run(name,[*base,'--phase','probe','--index',case['index'],'--replica',replica,
                        '--mode',mode,'--output',job.out/name],plan['childSeconds'])
                    assert read(folder/'result.json')['passed'];done+=1
                    job.record(completedSearches=done,expectedSearches=len(cases)*4)
        result=summary(plan,job.out);result['protocolSha256']=sha(args.plan)
        save(job.out/'gate.json',result);job.record(searchImpactPassed=result['passed'])


if __name__=='__main__':main()
