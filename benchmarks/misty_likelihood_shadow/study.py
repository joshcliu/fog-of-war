"""Fresh diagnostic play, sealed forecasts, private conditioning, then truth audit."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha
from benchmarks.misty_likelihood_shadow.advisory import forecast, condition, digest, unavailable


def contracts(binary):
    from benchmarks.misty_observation_prior.study import contracts as prior_contracts
    old = prior_contracts(binary)
    p = dict(supported=True, endpoint=4, queryDigest='abc', states={
        'a':dict(label='obs', model=.6, uniform=.25),
        'b':dict(label='obs', model=.2, uniform=.25),
        'c':dict(label='else', model=.2, uniform=.5)})
    r = condition(p, 'abc', 4, 'obs')
    assert r['weights'] == {'a':.625, 'b':.375}
    assert r['uniformMoveWeights'] == {'a':.5, 'b':.5}
    before = digest(p)
    for query, endpoint, obs in [('wrong',4,'obs'),('abc',3,'obs'),('abc',4,'absent')]:
        r = condition(p,query,endpoint,obs)
        assert r['supported'] is False and r['weights'] is None and r['states'] == []
    r = condition(unavailable('empty','abc',4),'abc',4,'obs')
    assert not r['supported'] and r['weights'] is None and digest(p) == before
    q = dict(ply=2)
    r = forecast(q,binary,time.monotonic()-1)
    assert not r['supported'] and r['weights'] is None and r['reason'].startswith('deadline')
    return dict(passed=True,prior=old,explicitUnsupported=True,staleRejected=True,
                noBeliefMutation=True,mixtureFloor=True,strengthEvidence=False)


def parity(plan,mode,stockfish):
    import chess
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(stockfish,enabled=True)
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_likelihood_shadow.collector import controller_class,capture
    from benchmarks.misty_hidden_captor.integration import portable_read
    seed=plan['paritySeed'];cls=Controller if mode=='parent' else controller_class(True,seed,mode=='on')
    c=cls(False,seed)
    try:
        fixture=json.loads((ROOT/plan['normalCase']).read_text())
        for e in fixture['events'][:4]:
            if e['kind']=='own':c.own=chess.Move.from_uci(e['ownMove'])
            c.accept([e['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.size==302 and c.enum.native.finished()
        with patch.object(Path,'read_text',portable_read):
            move,row=c.play([],180.,2.,fixed_iterations=8)
        assert row['source']=='search' and row['iterations']==8
        engine=c.strategy._engine;snapshot=c.enum.snapshot
        shadow=capture(c,seed,row) if mode=='on' else None
        assert c.enum.snapshot==snapshot and move==c.own
        assert engine._stockfish.fallback_count==engine._stockfish.restart_count==0
        assert row['decisionSeconds']<=row['budgetSeconds']+.1
        return dict(passed=True,mode=mode,shadow=shadow,strengthEvidence=False,
            fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
                treeNodes=row['treeNodes'],policy={m.uci():v for m,v in engine.last_solution.strategy_at_root.items()},
                rng=repr(engine.rng.getstate()),risk=row['kingGuard']['counts'],values=row['kingGuard']['values']))
    finally:c.close()


def match(plan,color,stockfish,out):
    from referee import run_match,FowBoard,fow_moves,observation
    from benchmarks.misty_v1_opponents.match import audit_protocol
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_bridge.adapter import PrivateHistory
    spec=plan['game'];seed=spec['seed'];sides=[color,'black' if color=='white' else 'white']
    paths=[out/'idle.jsonl',out/'opening.jsonl'];commands=[]
    for i,kind in enumerate(['idle','opening']):
        commands.append([sys.executable,str(ROOT/'benchmarks/misty_likelihood_shadow/collector.py'),
            '--diagnostic-kind',kind,'--shadow-record','--bounded','--king-guard','--deadline-contract',
            '--seed',str(seed+i*1000000),'--stockfish',stockfish,'--metrics',str(paths[i])])
    ordered=commands if color=='white' else commands[::-1];save(out/'commands.json',ordered)
    replay=run_match(*ordered,base=spec['base'],increment=spec['increment'],max_plies=spec['maxPlies'])
    save(out/'replay.json',replay)
    assert not replay.get('failedSide') and replay['result']!='*',replay['reason']
    rows=[[json.loads(s) for s in p.read_text().splitlines()] for p in paths]
    startup=audit_protocol(replay,dict(zip(sides,rows)),{s:'bounded-misty' for s in sides},spec)
    counts=[]
    for index,group in enumerate(rows):
        side=sides[index];history=PrivateHistory(side=='white');seen=-1;count=0
        for row in group:
            while seen<row['ply']:
                seen+=1;history.accept(replay['frames'][seen][side])
            if index==0:audit_idle(row)
            expected=8<=row['ply']<=57 and (row['ply']-int(side=='black'))%8==0
            assert ('likelihoodShadow' in row)==expected
            if not expected:continue
            e=row['likelihoodShadow'];count+=1
            assert e['snapshot']==row['snapshot'] and e['independentRandomness'] and e['decisionAlreadyChosen']
            assert e['seconds']<=plan['maxTelemetrySeconds']
            assert len(e['roots'])==len(set(e['roots']))==min(256,row['currentWorlds'])
            legal={m.uci() for m in history.legal_moves()}
            for fen in e['roots']:
                b=FowBoard(fen)
                assert observation(b,side=='white')==history.current and b.turn==(side=='white')
                assert {m.uci() for m in fow_moves(b)}==legal
        counts.append(count)
    return dict(passed=True,result=replay['result'],reason=replay['reason'],plies=len(replay['frames'])-1,
        snapshots=counts,emergencyDecisions=[sum(r['source']=='emergency' for r in g) for g in rows],
        startup=startup,strengthEvidence=False)


def export(plan,out):
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    base=ROOT/plan['output'];streams=[]
    for color in ['white','black']:
        directory=base/('game-'+color)
        for kind,side in [('idle',color),('opening','black' if color=='white' else 'white')]:
            wire,own=private_fixture(directory/'replay.json',side);queries=[]
            for row in map(json.loads,(directory/(kind+'.jsonl')).read_text().splitlines()):
                if 'likelihoodShadow' not in row:continue
                ply=row['ply'];e=row['likelihoodShadow'];last=min(ply+1,max(wire))
                assert own[ply]==row['move'] and e['snapshot']['endpoint']==ply
                queries.append(dict(ply=ply,color=side,move=row['move'],roots=e['roots'],
                    snapshot=e['snapshot'],censored=ply+1 not in wire,
                    observations=[wire[i] for i in range(last+1)]))
            ident=f'{color}-{kind}';save(out/(ident+'.json'),dict(id=ident,queries=queries,privateInputsOnly=True))
            streams.append(dict(id=ident,color=side,gameColor=color,kind=kind,queries=len(queries)))
    return dict(passed=True,streams=streams,strengthEvidence=False)


def predictions(features,binary,out):
    values=[]
    for query in features['queries']:
        p=forecast(query,binary,time.monotonic()+30.)
        values.append(dict(ply=query['ply'],forecast=p))
    save(out/'sealed.json',dict(id=features['id'],predictions=values))
    return dict(passed=True,sha256=sha(out/'sealed.json'),queries=len(values),
        supported=sum(v['forecast']['supported'] for v in values),strengthEvidence=False)


def posteriors(plan,ident,out):
    from referee import FowBoard,fow_moves,observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    base=ROOT/plan['output'];game_color,kind=ident.split('-');side=game_color if kind=='idle' else ('black' if game_color=='white' else 'white')
    wire,_=private_fixture(base/('game-'+game_color)/'replay.json',side)
    queries=json.loads((base/'export'/(ident+'.json')).read_text())['queries']
    sealed=base/('predict-'+ident)/'sealed.json';saved=json.loads(sealed.read_text())['predictions'];values=[]
    for query,entry in zip(queries,saved,strict=True):
        ply=query['ply'];p=entry['forecast'];assert entry['ply']==ply and digest(query)==p['queryDigest']
        if ply+2 not in wire:
            values.append(dict(ply=ply,censored=True));continue
        posterior=condition(p,digest(query),ply+2,wire[ply+2])
        row=dict(ply=ply,censored=False,posterior=posterior)
        if posterior['supported']:
            history=PrivateHistory(side=='white')
            for i in range(ply+3):history.accept(wire[i])
            legal={m.uci() for m in history.legal_moves()};risks={m:dict(uniform=0.,model=0.) for m in legal}
            n=len(posterior['states'])
            for fen in posterior['states']:
                b=FowBoard(fen)
                assert b.turn==(side=='white') and observation(b,side=='white')==history.current
                assert {m.uci() for m in fow_moves(b)}==legal
                for move in legal:
                    r=risk(b,move,side=='white');assert isinstance(r,bool)
                    risks[move]['uniform']+=int(r)/n
                    risks[move]['model']+=int(r)*posterior['weights'][fen]
            row['riskEstimates']=risks
        values.append(row)
    save(out/'sealed-posteriors.json',dict(id=ident,forecastSha256=sha(sealed),values=values))
    return dict(passed=True,queries=len(values),strengthEvidence=False)


def audit(plan,out):
    import chess
    from referee import FowBoard
    from benchmarks.misty_fallback_knowledge.support_audit import risk
    base=ROOT/plan['output'];streams=json.loads((base/'export/result.json').read_text())['streams'];rows=[]
    # Only this stage uses actual opponent moves to reconstruct truth, after
    # every private forecast and posterior has already been sealed.
    for stream in streams:
        ident=stream['id'];replay=json.loads((base/('game-'+stream['gameColor'])/'replay.json').read_text())
        truth=FowBoard();boards=[truth.copy(stack=False)]
        for frame in replay['frames'][1:]:
            truth.push(chess.Move.from_uci(frame['move']));boards.append(truth.copy(stack=False))
        posterior_path=base/('condition-'+ident)/'sealed-posteriors.json'
        data=json.loads(posterior_path.read_text());predpath=base/('predict-'+ident)/'sealed.json'
        assert data['forecastSha256']==sha(predpath)
        for entry in data['values']:
            row=dict(id=ident,ply=entry['ply'],censored=entry['censored'])
            if entry['censored']:rows.append(row);continue
            p=entry['posterior'];row['supported']=p['supported']
            if p['supported']:
                n=len(p['states']);b=boards[p['endpoint']];fen=b.fen(en_passant='xfen')
                row.update(worlds=n,nonuniform=max(p['weights'].values())-min(p['weights'].values())>1e-12,
                    truthRepresented=fen in p['states'],truthUniformMass=1/n if fen in p['states'] else 0.,
                    truthModelMass=p['weights'].get(fen,0.),modelEvidence=p['modelEvidence'],
                    distinctEvidence=p['distinctEvidence'],uniformMoveEvidence=p['uniformMoveEvidence'])
                risks=entry['riskEstimates'];actual={m:risk(b,m,stream['color']=='white') for m in risks}
                assert all(isinstance(r,bool) for r in actual.values())
                row['riskBrier']={arm:sum((r[arm]-int(actual[m]))**2 for m,r in risks.items())/len(risks)
                    for arm in ['uniform','model']}
            else:
                assert p['weights'] is None and p['states']==[]
                row['reason']=p['reason']
            rows.append(row)
    valid=[r for r in rows if r.get('supported')];nonuniform=sum(r['nonuniform'] for r in valid)
    checks=dict(enoughSupported=len(valid)>=plan['gate']['minimumSupported'],nonuniform=nonuniform>=1)
    save(out/'rows.json',rows)
    return dict(passed=True,pilotGatePassed=all(checks.values()),checks=checks,queries=len(rows),
        censored=sum(r['censored'] for r in rows),supported=len(valid),nonuniform=nonuniform,
        unsupportedReasons=dict(Counter(r['reason'] for r in rows if 'reason' in r)),
        truthRepresented=sum(r['truthRepresented'] for r in valid),
        riskBrier={a:sum(r['riskBrier'][a] for r in valid)/len(valid) if valid else None for a in ['uniform','model']},
        interpretation='Two capped fixed-work diagnostic games; no strength or efficacy claim. No automatic integration.',
        strengthEvidence=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--stage');p.add_argument('--mode');p.add_argument('--features',type=Path)
    p.add_argument('--output',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_text())
    runtime=json.loads((ROOT/plan['manifest']).read_text());binary=ROOT/plan['policyBinary'];stockfish=runtime['stockfish']
    if a.stage:
        if a.stage=='contracts':value=contracts(binary)
        elif a.stage=='parity':value=parity(plan,a.mode,stockfish)
        elif a.stage=='game':value=match(plan,a.mode,stockfish,a.output)
        elif a.stage=='export':value=export(plan,a.output)
        elif a.stage=='predict':value=predictions(json.loads(a.features.read_text()),binary,a.output)
        elif a.stage=='condition':value=posteriors(plan,a.mode,a.output)
        elif a.stage=='audit':value=audit(plan,a.output)
        else:raise ValueError(a.stage)
        save(a.output/'result.json',value);return
    with locked_job(a.plan) as job:
        base=[runtime['pythonPath'],__file__,'--plan',a.plan.resolve()]
        def run(label,stage,extra=(),seconds=90):
            return job.run(label,[*base,'--stage',stage,*extra,'--output',job.out/label],seconds)
        run('contracts','contracts')
        fingers=[]
        for mode in ['parent','off','on']:
            folder=run('parity-'+mode,'parity',['--mode',mode])
            fingers.append(json.loads((folder/'result.json').read_text())['fingerprint'])
        assert fingers[0]==fingers[1]==fingers[2], 'Telemetry changed fixed-work parent decision'
        save(job.out/'preflight-gate.json',dict(passed=True,parity=True,strengthEvidence=False))
        for color in ['white','black']:run('game-'+color,'game',['--mode',color],seconds=480)
        run('export','export')
        streams=json.loads((job.out/'export/result.json').read_text())['streams']
        for s in streams:run('predict-'+s['id'],'predict',['--features',job.out/'export'/(s['id']+'.json')],seconds=240)
        save(job.out/'forecast-seals.json',{s['id']:sha(job.out/('predict-'+s['id'])/'sealed.json') for s in streams})
        for s in streams:run('condition-'+s['id'],'condition',['--mode',s['id']],seconds=240)
        save(job.out/'posterior-seals.json',{s['id']:sha(job.out/('condition-'+s['id'])/'sealed-posteriors.json') for s in streams})
        run('audit','audit',seconds=90)
        save(job.out/'gate.json',json.loads((job.out/'audit/result.json').read_text()))
        save(job.out/'completion-audit.json',dict(passed=True,sourcePins=len(plan['hashes']),
            processes=len(job.state['attempts']),failures=0,strengthEvidence=False,completedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':main()
