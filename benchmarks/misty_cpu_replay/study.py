"""Fixed-private-support decision sensitivity to available scheduling time.

All preparation follows recorded own moves. Opponent moves and true boards are
stripped before any bot process runs. Fresh cold evaluators and identical private
snapshots isolate the measured decision; this does not reconstruct arena RNG,
Stockfish cache, or the server's original hidden retained belief.
"""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path): return json.loads(Path(path).read_text())


def seal(plan, out):
    """Metadata-only separation; all cases selected in the protocol in advance."""
    folder = out/'private'; folder.mkdir(); records = []
    for case in plan['cases']:
        game = read(ROOT/case['replay']); side = case['side']; target = case['ply']
        assert game['white' if side == 'black' else 'black'] == 'Foggy Fischer'
        frames = game['frames']; index = 0 if side == 'white' else 1
        assert target % 2 == index and frames[target]['ply'] == target
        feature = dict(id=case['id'], side=side, ply=target,
            observations=[f[side] for f in frames[:target+1]],
            ownMoves={str(p):frames[p+1]['move'] for p in range(index,target,2)},
            clocks={str(p):frames[p]['clocks'][index] for p in range(index,target+1,2)},
            increment=game['timeControl']['incrementSeconds'], privateInputsOnly=True)
        assert all(len(s)==64 and set(s)<=set('?-PNBRQKpnbrqk') for s in feature['observations'])
        dest = folder/(case['id']+'.json'); save(dest, feature)
        records.append(dict(path=str(dest.relative_to(ROOT)), sha256=sha(dest)))
    save(out/'private-seal.json', dict(cases=records, refereeTruthInInputs=False))


def setup(plan):
    sys.path[:0] = [str(ROOT/plan['native']), str(ROOT/plan['parentSource']/'src')]
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(read(ROOT/plan['manifest'])['stockfish'], enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1', FOW_EQ_CF_REACH='1', FOW_INFORMATION_COST='0')
    from benchmarks.misty_idle_budget.policy import Controller
    from benchmarks.misty_rules_baselines.telemetry import observed_controller
    return observed_controller(Controller)


def accept(controller, feature, start, end):
    import chess
    for ply in range(start,end+1):
        if str(ply-1) in feature['ownMoves']:
            controller.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
        controller.accept([feature['observations'][ply]])


def prepare(plan, index, out):
    Controller = setup(plan)
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    item = read(ROOT/plan['output']/'private-seal.json')['cases'][index]
    assert sha(ROOT/item['path']) == item['sha256']
    feature = read(ROOT/item['path']); c = Controller(feature['side']=='white', plan['prepareSeed']+index)
    rows = []; cursor = 0
    try:
        with patch.object(Path, 'read_text', portable_read):
            for ply in range(0 if c.side else 1,feature['ply'],2):
                accept(c,feature,cursor,ply); cursor=ply+1
                move,row = c.play([],feature['clocks'][str(ply)],feature['increment'])
                audit_decision(row,c.history.current,feature['side'])
                assert row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert row['error'] is None and row['uci']['hardKills']==0
                row['recordedContinuation'] = feature['ownMoves'][str(ply)]
                row['proposalMatchesRecorded'] = move.uci()==row['recordedContinuation']
                rows.append(row); save(out/'preparation-decisions.json',rows)
            accept(c,feature,cursor,feature['ply'])
            # Fixed one-second ordinary initial belief allowance; no extra rescue
            # or truth repair. This preparation is identical for both CPU arms.
            c.enum.advance(time.monotonic()+plan['captureBeliefSeconds'])
            c.enum.validate(c.enum.snapshot)
            fens = c.enum.native.get_by_index(list(range(c.enum.size)))
            engine = c.strategy._engine
            assert not engine.carryover_subtree and not engine.carryover_infosets
            snapshot = dict(feature=feature, fens=fens, originalSnapshot=c.enum.snapshot.__dict__,
                originalStats=list(c.enum.native.stats()),
                previousValue=engine.gadget_blueprint._prev_value,
                originalLegalMoves=sorted(m.uci() for m in c.history.legal_moves()),
                seed=plan['prepareSeed']+index, sourceHashes=plan['runtimeIdentity'],
                relativeEndpointOnly=True, coldEvaluatorInTrials=True,
                reconstructedHistoryNotArenaState=True)
            save(out/'snapshot.json',snapshot)
            return dict(passed=True, id=feature['id'], worlds=len(fens),
                available=bool(fens), coverage=snapshot['originalSnapshot']['coverage'],
                priorDecisions=len(rows),priorSources=dict(Counter(r['source'] for r in rows)),
                priorProposalsMatchRecorded=sum(r['proposalMatchesRecorded'] for r in rows),
                snapshotSha256=sha(out/'snapshot.json'))
    finally: c.close()


def decision(plan,index,seed,fixed,out):
    from benchmarks.misty_cpu_replay.duty import handshake
    Controller=setup(plan)
    import chess
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    base=ROOT/plan['output']/f'prepare-{index}'
    snapshot=read(base/'snapshot.json');assert sha(base/'snapshot.json')==read(base/'result.json')['snapshotSha256']
    feature=snapshot['feature'];c=Controller(feature['side']=='white',seed)
    try:
        accept(c,feature,0,feature['ply'])
        legal=sorted(m.uci() for m in c.history.legal_moves())
        assert legal==snapshot['originalLegalMoves']
        assert snapshot['fens'], 'No valid private support; do not invent worlds or reroll'
        for fen in snapshot['fens']:
            board=FowBoard(fen)
            assert board.turn==c.side and observation(board,c.side)==c.history.current
            assert sorted(m.uci() for m in fow_moves(board))==legal
        c.enum=IdleBudgetEnumerator(c.side,seed,initial_fens=snapshot['fens'])
        engine=c.strategy._engine;engine.enumerator=c.enum
        c.enum.advance(time.monotonic()+.1)
        assert c.enum.size==len(snapshot['fens']) and c.enum.native.finished()
        engine.gadget_blueprint.set_prev_value(snapshot['previousValue'])
        before=dict(snapshotHash=sha(base/'snapshot.json'),seed=seed,legal=legal,
            previousValue=engine.gadget_blueprint._prev_value,rng=repr(engine.rng.getstate()))
        save(out/'before.json',before);handshake(out)
        with patch.object(Path,'read_text',portable_read):
            move,row=c.play([],feature['clocks'][str(feature['ply'])],feature['increment'],8 if fixed else None)
        save(out/'decision.json',row)
        audit_decision(row,c.history.current,feature['side']);audit_idle(row)
        assert move.uci() in legal and row['error'] is None
        assert row['decisionSeconds'] <= row['budgetSeconds']+plan['maxSchedulingOvershootSeconds']
        assert row['treeNodes']<=8192 and len(row['roots'])<=32
        assert row['uci']['hardKills']==row['uci']['restarts']==0
        assert row['source'] in ('search','search_checkpoint','book')
        solution=engine.last_solution
        fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
            treeNodes=row['treeNodes'],rng=repr(engine.rng.getstate()),
            policy={m.uci():p for m,p in solution.strategy_at_root.items()} if solution else None,
            actionValues={m.uci():v for m,v in solution.action_values_at_root.items()} if solution else None,
            kingCounts=row['kingGuard'].get('counts'),kingValues=row['kingGuard'].get('values'))
        if fixed:
            assert row['iterations']==8 and not row['searchInterrupted']
            assert all(g['completed'] for g in row['guards'])
        result=dict(passed=True,case=feature['id'],seed=seed,fixed=fixed,before=before,
            fingerprint=fingerprint,seconds=row['decisionSeconds'],
            stopEvents=row['performanceDiagnostic']['stopEvents'],source=row['source'],
            guardIncomplete=row['guardIncomplete'],relativeEndpointOnly=True,
            strengthEvidence=False,originalCoverage=snapshot['originalSnapshot']['coverage'])
        save(out/'result.json',result)
    finally:c.close()
    (out/'done').write_text('done\n')


def calibration(out):
    from benchmarks.misty_cpu_replay.duty import handshake
    handshake(out);wall=time.monotonic();cpu=time.process_time();value=7
    for _ in range(6000000):value=(value*1664525+1013904223)%4294967296
    save(out/'result.json',dict(passed=True,value=value,cpuSeconds=time.process_time()-cpu,
        seconds=time.monotonic()-wall))
    (out/'done').write_text('done\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('prepare','driver','decision','calibration'))
    p.add_argument('--index',type=int);p.add_argument('--seed',type=int)
    p.add_argument('--fixed',action='store_true');p.add_argument('--fraction',type=float,default=1.)
    p.add_argument('--output',type=Path);p.add_argument('--calibration',action='store_true')
    a=p.parse_args();plan=read(a.plan)
    if a.mode=='prepare':save(a.output/'result.json',prepare(plan,a.index,a.output));return
    if a.mode=='calibration':calibration(a.output);return
    if a.mode=='decision':decision(plan,a.index,a.seed,a.fixed,a.output);return
    if a.mode=='driver':
        from benchmarks.misty_cpu_replay.duty import run
        command=[sys.executable,__file__,'--plan',str(a.plan.resolve()),'--mode',
            'calibration' if a.calibration else 'decision','--output',str(a.output)]
        if not a.calibration:
            command+=['--index',str(a.index),'--seed',str(a.seed)]
            if a.fixed:command+=['--fixed']
        run(command,a.output,a.fraction,timeout=plan['trialSeconds']);return
    with locked_job(a.plan) as job:
        assert read(ROOT/plan['parentPilot']/'result.json')['completed']
        seal(plan,job.out)
        def run(label,mode,*options,timeout=90):
            folder=job.out/label
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--mode',mode,'--output',folder,*options],timeout)
            return read(folder/'result.json')
        controls=[run('calibration-'+label,'driver','--calibration','--fraction',fraction)
            for label,fraction in [('full',1.),('third',1./3.)]]
        assert controls[0]['value']==controls[1]['value']
        ratio=controls[1]['seconds']/controls[0]['seconds']
        assert 1.8<=ratio<=4.8 and .65<=controls[1]['cpuSeconds']/controls[0]['cpuSeconds']<=1.5
        save(job.out/'calibration-gate.json',dict(passed=True,wallRatio=ratio,controls=controls))
        prepared=[];results=[]
        # The opening is also the preregistered fixed-work parity context.
        prepared.append(run('prepare-0','prepare','--index',0,timeout=plan['preparationSeconds']))
        assert prepared[0]['available']
        for seed in plan['paritySeeds']:
            group=[run(f'parity-{seed}-{label}','driver','--index',0,'--seed',seed,
                '--fixed','--fraction',fraction) for label,fraction in [('full',1.),('third',1./3.)]]
            assert group[0]['before']==group[1]['before']
            assert group[0]['fingerprint']==group[1]['fingerprint']
        save(job.out/'parity-gate.json',dict(passed=True,seeds=plan['paritySeeds']))
        for index in range(1,len(plan['cases'])):
            prepared.append(run(f'prepare-{index}','prepare','--index',index,timeout=plan['preparationSeconds']))
        for index,item in enumerate(prepared):
            if not item['available']:continue  # Report missing support; no synthetic replacement.
            for n,seed in enumerate(plan['decisionSeeds']):
                rates=[('full',1.),('third',1./3.)]
                if (index+n)%2:rates.reverse()
                group=[run(f'decision-{index}-{seed}-{label}','driver','--index',index,
                    '--seed',seed,'--fraction',fraction) for label,fraction in rates]
                assert group[0]['before']==group[1]['before']
                assert group[0]['fingerprint']['roots']==group[1]['fingerprint']['roots']
                results.append(dict(case=index,seed=seed,order=[v[0] for v in rates],decisions=group))
                save(job.out/'comparisons.json',results)
        save(job.out/'result.json',dict(completed=True,prepared=prepared,comparisons=len(results),
            changedMoves=sum(x['decisions'][0]['fingerprint']['move']!=x['decisions'][1]['fingerprint']['move'] for x in results),
            strengthEvidence=False,goalAchieved=False,arenaEquivalent=False,
            next='Analyze all paired work/guard outcomes; unavailable histories remain negative evidence. No games automatically follow.'))


if __name__=='__main__':main()
