import json
from pathlib import Path
import sys
from sketch5_parallel import ROOT,LINUX,save,sha
from .build import SUPPORT,patch
from .audit import audit_metrics
MODEL_SUPPORT=ROOT/'benchmarks/modeled_belief_budget'

def run(output,execute):
    snapshot=patch(output);pre=output/'preflight';pre.mkdir()
    binary=snapshot/'reference/assets/obscuro'
    execute(['g++','-std=c++17','-O3','-DNDEBUG','-pthread',snapshot/'native/obscuro.cpp','-o',binary],'preflight/build-candidate',180)
    includes=['-I',snapshot/'native']
    sources={'aux-tests':SUPPORT/'tests.cpp','private-probe':SUPPORT/'private_probe.cpp','native-tests':snapshot/'native/tests.cpp','model-tests':MODEL_SUPPORT/'tests.cpp',
        'sampler-tests':ROOT/'benchmarks/opponent_model/sampler_tests.cpp','model-probe':MODEL_SUPPORT/'probe.cpp',
        'controller-probe':SUPPORT/'controller_probe.cpp','policy-probe':ROOT/'benchmarks/opponent_model/probe.cpp'}
    for name,source in sources.items():
        execute(['g++','-std=c++17','-O2','-pthread',*includes,source,'-o',pre/name],'preflight/build-'+name,180)
        if name.endswith('tests'):execute([pre/name],'preflight/check-'+name,180)
    execute([sys.executable,'-m','unittest','discover','-s','tests','-p','test_modeled_belief_budget.py','-v'],'preflight/gate-tests',180)
    execute([sys.executable,MODEL_SUPPORT/'official_tests.py',snapshot],'preflight/official-oracle',300)
    # Exact default-off parity, using real frozen Stockfish and fixed work.
    for name,root in [('frozen',LINUX/'incumbent'),('off',snapshot)]:
        execute(['g++','-std=c++17','-O2','-pthread','-I',root/'native',ROOT/'benchmarks/time_management/replay_probe.cpp','-o',pre/(name+'-replay')],
            'preflight/build-'+name+'-replay',180)
    fixture=ROOT/'results/research-round-2026-10-20/root-budget-128-41001/41001-white.json'
    frames=json.loads(fixture.read_text())['frames'];parity={};clock_rows=[]
    for color in ('black','white'):
        side=color=='white';lines=[f'{int(side)} 32 16 798001'];count=0
        for i,frame in enumerate(frames[:-1]):
            lines.append('observe '+frame[color])
            if (frame['ply']%2==0)==side:
                lines+=['solve','move '+frames[i+1]['move']];count+=1
                if count==4:break
        rows={}
        for name,root in [('frozen',LINUX/'incumbent'),('off',snapshot)]:
            folder=f'preflight/parity-{color}-{name}'
            execute([pre/(name+'-replay'),root/'reference/assets/stockfish14'],folder,180,'\n'.join(lines)+'\n')
            rows[name]=[json.loads(x) for x in (output/folder/'stdout.txt').read_text().splitlines()]
        if len(rows['off'])!=count or len(rows['frozen'])!=count:raise ValueError('Missing parity decisions')
        for old,new in zip(rows['frozen'],rows['off']):
            for key in set(old)|set(new):
                if 'Seconds' not in key and old.get(key)!=new.get(key):raise ValueError('Default-off parity failed: '+key)
        parity[color]=count
        commands=[];target=None
        for i,frame in enumerate(frames[:-1]):
            commands.append('observe '+frame[color])
            if (frame['ply']%2==0)==side:
                if frame['ply']>=20:commands.append('solve');target=frame;break
                commands+=['warm','move '+frames[i+1]['move']]
        if target is None:raise ValueError('Development clock fixture too short')
        for clock in (180,20,2,.2):
            for increment,mode in [(2,'mock'),(.05,'mock'),(0,'mock'),(2,'engine')]:
                folder=f'preflight/clock-{mode}-{color}-{clock}-{increment}'
                execute([pre/'controller-probe','-' if mode=='mock' else snapshot/'reference/assets/stockfish14'],folder,180,f'{int(side)} {clock} {increment}\n'+'\n'.join(commands)+'\n')
                m=json.loads((output/folder/'stdout.txt').read_text());audit_metrics([m]);budget=min(max(0,clock-min(.35,max(.015,.15*clock))),increment+clock/35)
                if abs(m['turnBudget']-budget)>1e-9 or m['modelAllowanceSeconds']>min(.25,.1*budget)+1e-6:
                    raise ValueError('Clock formula mismatch')
                if m['modelWorkSeconds']>m['modelAllowanceSeconds']+.005 or m['modelDeadlineOverrunSeconds']>.005:
                    raise ValueError('Nested clock accounting failed')
                if m['modelRecoveries'] or m['decisionSeconds']>clock:raise ValueError('Recovery/hard-clock violation')
                # Referee board used only after the native decision for legality.
                from referee import FowBoard,fow_moves
                board=FowBoard()
                for frame in frames[1:target['ply']+1]:board.push_uci(frame['move'])
                if m['move'] not in {a.uci() for a in fow_moves(board)}:
                    raise ValueError('Illegal controller choice')
                clock_rows.append({'mode':mode,'color':color,'remaining':clock,'increment':increment,'metrics':m})
    summary={'passed':True,'defaultOffDecisions':parity,'clockCases':len(clock_rows),'mockClockCases':24,'realEngineClockCases':8,'maxWorlds':4096,'fixtureSha256':sha(fixture),
        'nativeTests':'passed','analyticModelTests':'passed','uniqueSamplerPrivacyTests':'passed','officialOracleTests':'passed',
        'gateTests':'passed','binarySha256':sha(binary),'defaultChanged':False}
    save(pre/'clock-audit.json',clock_rows)
    summary.update(extra_checks(output,snapshot,execute))
    save(pre/'summary.json',summary)
    save(snapshot/'linux-build.json',{'binarySha256':sha(binary),'sourceSha256':{
        str(p.relative_to(snapshot)):sha(p) for p in (snapshot/'native').glob('*') if p.is_file()}})
    return snapshot


def extra_checks(output,snapshot,execute):
    from referee import FowBoard,fow_moves,observation
    pre=output/'preflight'
    previous=ROOT/'results/sketch5-clock-breadth-2026-10-27/candidate'
    fixture=ROOT/'results/research-round-2026-10-20/root-budget-128-41001/41001-white.json'
    frames=json.loads(fixture.read_text())['frames']
    for name,root in [('prior',previous),('off',snapshot)]:
        execute(['g++','-std=c++17','-O2','-pthread','-I',root/'native',SUPPORT/'off_probe.cpp','-o',pre/(name+'-model-parity')],
            'preflight/build-'+name+'-model-parity',180)
    parity={}
    for color in ('black','white'):
        side=color=='white';lines=[f'{int(side)} 32 16 80700001'];count=0
        for i,frame in enumerate(frames[:-1]):
            lines.append('observe '+frame[color])
            if (frame['ply']%2==0)==side:
                lines+=['solve','move '+frames[i+1]['move']];count+=1
                if count==4:break
        rows={}
        for name,root in [('prior',previous),('off',snapshot)]:
            folder=f'preflight/model-parity-{color}-{name}'
            execute([pre/(name+'-model-parity'),root/'reference/assets/stockfish14'],folder,180,'\n'.join(lines)+'\n')
            rows[name]=[json.loads(x) for x in (output/folder/'stdout.txt').read_text().splitlines()]
        if any(len(v)!=4 for v in rows.values()):raise ValueError('Missing model parity decisions')
        for old,new in zip(rows['prior'],rows['off']):
            for key in set(old)|set(new):
                if 'Seconds' not in key and old.get(key)!=new.get(key):raise ValueError('Recovery-disabled model parity failed: '+key)
        parity[color]=4
    plan=json.loads((ROOT/'benchmarks/plans/sketch5-aux-recovery-2026-10-27.json').read_text())
    cases=[]
    for index,spec in enumerate(plan['engineeringCases']):
        path=ROOT/spec['replay']
        if sha(path)!=spec['replaySha256']:raise ValueError('Private fixture changed')
        frames=json.loads(path.read_text())['frames'];color=spec['color'];side=color=='white'
        lines=[f'{int(side)} {80700001+index}'];target=frames[spec['ply']]
        for i,frame in enumerate(frames[:spec['ply']+1]):
            lines.append('observe '+frame[color])
            if (frame['ply']%2==0)==side:
                clock=frame['clocks'][0 if side else 1]
                if i==spec['ply']:lines.append('rescue '+str(clock));break
                lines+=['warm '+str(clock),'move '+frames[i+1]['move']]
        folder=f'preflight/private-case-{index:02d}'
        execute([pre/'private-probe'],folder,300,'\n'.join(lines)+'\n')
        m=json.loads((output/folder/'stdout.txt').read_text());audit_metrics([m])
        # Referee truth is constructed only after native inference is complete.
        actual=FowBoard()
        for frame in frames[1:spec['ply']+1]:actual.push_uci(frame['move'])
        legal={a.uci() for a in fow_moves(actual)}
        if m['move'] not in legal:raise ValueError('Illegal private diagnostic action')
        support=m.pop('restoredSupport');truth_present=False
        if m['auxRecoveryCommitted']:
            if len(support)!=m['auxRecoveryStates']:raise ValueError('Lost transfer audit support')
            for fen in support.values():
                board=FowBoard(fen)
                if board.turn!=side or observation(board,side)!=target[color] or {a.uci() for a in fow_moves(board)}!=legal:
                    raise ValueError('Independent referee rejected recovered support')
                truth_present|=board.fen(en_passant='fen')==actual.fen(en_passant='fen')
        elif support:raise ValueError('Uncommitted support exposed')
        cases.append({**spec,'injectedFailure':True,'strengthEvidence':False,'metrics':m,
            'restoredTrueState':truth_present,'supportStates':len(support),'officialAuditPassed':True})
        save(pre/'private-case-summary.json',{'complete':False,'cases':cases})
        print('Auxiliary recovery private engineering case',index+1,'/',len(plan['engineeringCases']),m['auxRecoveryReason'],flush=True)
    commits=sum(c['metrics']['auxRecoveryCommitted'] for c in cases)
    resumed=sum(c['metrics']['auxRecoveryCommitted'] and not c['metrics']['fallback'] for c in cases)
    result={'complete':True,'cases':cases,'commits':commits,'resumedSearches':resumed,'strengthEvidence':False,
        'passesGate':len(cases)==13 and commits>=1 and resumed>=1}
    save(pre/'private-case-summary.json',result)
    if not result['passesGate']:raise ValueError('Recovery engineering path not exercised; no games')
    return {'recoveryDisabledModelParity':parity,'privateEngineeringCases':len(cases),
        'injectedFailureRecoveries':commits,'injectedFailureResumedSearches':resumed,'recoveryTests':'passed'}
