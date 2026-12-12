"""New mechanism study: frozen catastrophe shortcut under controlled scheduling.

V1's stopped CPU study is immutable. Here a caught commit deadline with a legal
retained checkpoint is an explicitly counted measurement, not an integrity pass
for that older protocol. No strength or release decision follows automatically.
"""
import argparse
import json
from pathlib import Path
import sys
import time
from types import MethodType
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_cpu_replay.study import setup,accept,calibration
from benchmarks.misty_cpu_replay.duty import handshake,run as duty_run


def read(path):return json.loads(Path(path).read_text())


def classify(row,legal):
    assert row['move'] in legal and row['source'] in ('search','search_checkpoint','book')
    assert row['uci']['hardKills']==row['uci']['restarts']==0
    assert row['kingGuard']['completed']
    assert all(g['completed'] or g['input']==g['output'] for g in row['guards'])
    if row['error'] is not None:
        assert row['error']=='whole-turn commit deadline'
        assert row['source']=='search_checkpoint' and row['retainedCommitUsed']
        assert row['completedPolicyRetained'] and row['retainedCommitStage']
        return 'caught commit deadline with legal completed checkpoint'
    return 'ordinary completion'


def contracts(plan):
    import copy
    folder=ROOT/plan['deadlineFixture'];row=read(folder/'decision.json');legal=read(folder/'before.json')['legal']
    assert classify(row,legal)=='caught commit deadline with legal completed checkpoint'
    mutations=[lambda r:r.update(error='search integrity: corrupt tree'),
        lambda r:r.update(source='emergency'),lambda r:r.update(retainedCommitUsed=False),
        lambda r:r.update(completedPolicyRetained=False),lambda r:r.update(move='a1a1'),
        lambda r:r['kingGuard'].update(completed=False),
        lambda r:r['guards'][-1].update(completed=False,output='a1a1')]
    for mutate in mutations:
        bad=copy.deepcopy(row);mutate(bad)
        try:classify(bad,legal)
        except AssertionError:pass
        else:raise AssertionError('Invalid checkpoint accepted')
    return dict(passed=True,corruptionControls=len(mutations),priorFailurePreserved=True)


def decision(plan,index,seed,arm,fixed,out):
    Controller=setup(plan)
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    from benchmarks.misty_catastrophe_shortcircuit.patch import make_shortcircuit
    import fow_chess.engine_v2 as engine_module
    path=ROOT/plan['snapshots'][index];snapshot=read(path)
    assert sha(path)==plan['hashes'][str(path.relative_to(ROOT))]
    feature=snapshot['feature'];c=Controller(feature['side']=='white',seed)
    try:
        accept(c,feature,0,feature['ply']);legal=sorted(m.uci() for m in c.history.legal_moves())
        assert legal==snapshot['originalLegalMoves'] and snapshot['fens']
        for fen in snapshot['fens']:
            board=FowBoard(fen)
            assert board.turn==c.side and observation(board,c.side)==c.history.current
            assert sorted(m.uci() for m in fow_moves(board))==legal
        c.enum=IdleBudgetEnumerator(c.side,seed,initial_fens=snapshot['fens'])
        engine=c.strategy._engine;engine.enumerator=c.enum;c.enum.advance(time.monotonic()+.1)
        assert c.enum.size==len(snapshot['fens']) and c.enum.native.finished()
        engine.gadget_blueprint.set_prev_value(snapshot['previousValue'])
        original=engine_module.EngineV2._catastrophe_prune
        assert '_catastrophe_prune' not in vars(engine)
        if arm=='shortcut':engine._catastrophe_prune=MethodType(make_shortcircuit(engine_module),engine)
        before=dict(snapshotHash=sha(path),seed=seed,legal=legal,
            previousValue=engine.gadget_blueprint._prev_value,rng=repr(engine.rng.getstate()))
        save(out/'before.json',before);handshake(out)
        with patch.object(Path,'read_text',portable_read):
            move,row=c.play([],feature['clocks'][str(feature['ply'])],feature['increment'],8 if fixed else None)
        save(out/'decision.json',row)
        assert engine_module.EngineV2._catastrophe_prune is original
        audit_decision(row,c.history.current,feature['side']);audit_idle(row)
        classification=classify(row,legal)
        assert row['decisionSeconds']<=row['budgetSeconds']+plan['maxSchedulingOvershootSeconds']
        assert row['treeNodes']<=8192 and len(row['roots'])<=32
        solution=engine.last_solution
        fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
            treeNodes=row['treeNodes'],rng=repr(engine.rng.getstate()),
            policy={m.uci():p for m,p in solution.strategy_at_root.items()} if solution else None,
            actionValues={m.uci():v for m,v in solution.action_values_at_root.items()} if solution else None,
            kingCounts=row['kingGuard'].get('counts'),kingValues=row['kingGuard'].get('values'))
        if fixed:
            assert classification=='ordinary completion' and row['iterations']==8
            assert not row['searchInterrupted'] and all(g['completed'] for g in row['guards'])
        save(out/'result.json',dict(passed=True,arm=arm,case=feature['id'],seed=seed,fixed=fixed,
            before=before,fingerprint=fingerprint,classification=classification,
            guards=row['guards'],guardIncomplete=row['guardIncomplete'],source=row['source'],
            error=row['error'],seconds=row['decisionSeconds'],strengthEvidence=False,
            originalCoverage=snapshot['originalSnapshot']['coverage'],relativeEndpointOnly=True))
    finally:c.close()
    (out/'done').write_text('done\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--mode',choices=('contracts','calibration','driver','decision'))
    p.add_argument('--output',type=Path);p.add_argument('--index',type=int);p.add_argument('--seed',type=int)
    p.add_argument('--arm',choices=('parent','shortcut'));p.add_argument('--fixed',action='store_true')
    p.add_argument('--fraction',type=float,default=1.);p.add_argument('--calibration',action='store_true')
    a=p.parse_args();plan=read(a.plan)
    if a.mode=='contracts':save(a.output/'result.json',contracts(plan));return
    if a.mode=='calibration':calibration(a.output);return
    if a.mode=='decision':decision(plan,a.index,a.seed,a.arm,a.fixed,a.output);return
    if a.mode=='driver':
        command=[sys.executable,__file__,'--plan',str(a.plan.resolve()),'--mode',
            'calibration' if a.calibration else 'decision','--output',str(a.output)]
        if not a.calibration:
            command+=['--index',str(a.index),'--seed',str(a.seed),'--arm',a.arm]
            if a.fixed:command+=['--fixed']
        duty_run(command,a.output,a.fraction,timeout=plan['trialSeconds']);return
    with locked_job(a.plan) as job:
        assert read(ROOT/plan['priorStoppedReview'])['cleanupVerified']
        def run(label,mode,*options):
            folder=job.out/label
            job.run(label,[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--mode',mode,'--output',folder,*options],plan['trialSeconds']+20)
            return read(folder/'result.json')
        run('contracts','contracts')
        calibration_rows=[run('calibration-'+label,'driver','--calibration','--fraction',rate)
            for label,rate in [('full',1.),('third',1./3.)]]
        ratio=calibration_rows[1]['seconds']/calibration_rows[0]['seconds']
        assert calibration_rows[0]['value']==calibration_rows[1]['value'] and 1.8<=ratio<=4.8
        assert .65<=calibration_rows[1]['cpuSeconds']/calibration_rows[0]['cpuSeconds']<=1.5
        save(job.out/'calibration-gate.json',dict(passed=True,wallRatio=ratio,rows=calibration_rows))
        for index in range(len(plan['snapshots'])):
            for seed in plan['paritySeeds']:
                group=[run(f'parity-{index}-{seed}-{arm}','driver','--index',index,'--seed',seed,
                    '--arm',arm,'--fixed') for arm in ['parent','shortcut']]
                assert group[0]['before']==group[1]['before'] and group[0]['fingerprint']==group[1]['fingerprint']
        save(job.out/'parity-gate.json',dict(passed=True,contexts=len(plan['snapshots']),seeds=plan['paritySeeds']))
        comparisons=[]
        for index in range(len(plan['snapshots'])):
            for number,seed in enumerate(plan['decisionSeeds']):
                for name,fraction in [('full',1.),('third',1./3.)]:
                    arms=['parent','shortcut'] if (index+number)%2==0 else ['shortcut','parent']
                    group={arm:run(f'decision-{index}-{seed}-{name}-{arm}','driver','--index',index,
                        '--seed',seed,'--arm',arm,'--fraction',fraction) for arm in arms}
                    assert group['parent']['before']==group['shortcut']['before']
                    assert group['parent']['fingerprint']['roots']==group['shortcut']['fingerprint']['roots']
                    comparisons.append(dict(case=index,seed=seed,fraction=fraction,order=arms,arms=group))
                    save(job.out/'comparisons.json',comparisons)
        additional=sum(x['arms']['parent']['guardIncomplete'] and not x['arms']['shortcut']['guardIncomplete'] for x in comparisons)
        reverse=sum(not x['arms']['parent']['guardIncomplete'] and x['arms']['shortcut']['guardIncomplete'] for x in comparisons)
        save(job.out/'result.json',dict(completed=True,mechanismGate=additional>=1 and reverse==0,
            comparisons=len(comparisons),additionalCompleteChecks=additional,reverseCases=reverse,
            caughtDeadlines={arm:sum(x['arms'][arm]['error'] is not None for x in comparisons) for arm in ['parent','shortcut']},
            changedMoves=sum(x['arms']['parent']['fingerprint']['move']!=x['arms']['shortcut']['fingerprint']['move'] for x in comparisons),
            strengthEvidence=False,goalAchieved=False,arenaEquivalent=False,
            next='Mechanism evidence only; unchanged Linux screen and independent cohort audit govern advancement.'))


if __name__=='__main__':main()
