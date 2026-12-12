"""Preregistered two-turn summary availability and exact read-only parity."""
import argparse
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha


def read(path):
    return json.loads(Path(path).read_text())


def prepare(plan,out):
    private=out/'private';private.mkdir()
    cases=[];skipped=[]
    for stream in plan['streams']:
        rows=[json.loads(s) for s in (ROOT/stream['metrics']).read_text().splitlines()]
        def eligible(row):
            return row['ply'] >= plan['minimumPly'] and row['source']=='search' and not row['error'] and 2<=len(row['roots'])<=32
        pairs=[(a,b) for a,b in zip(rows,rows[1:]) if eligible(a) and eligible(b) and b['ply']==a['ply']+2]
        if not pairs:
            skipped.append(stream['id']);continue
        a,b=pairs[0];wire={};own={}
        for e in read(ROOT/stream['replay'])['protocol']['events']:
            if e['side']!=stream['side'] or e['ply']>b['ply']:continue
            if e['direction']=='input' and len(e['text'])==64 and set(e['text'])<=set('?-PNBRQKpnbrqk'):
                assert e['ply'] not in wire;wire[e['ply']]=e['text']
            elif e['direction']=='output' and e['text'].startswith('move ') and e['ply']<b['ply']:
                assert str(e['ply']) not in own;own[str(e['ply'])]=e['text'].split()[1]
        assert set(wire)==set(range(b['ply']+1))
        assert own[str(a['ply'])]==a['move']
        feature=dict(id=stream['id'],side=stream['side'],privateInputsOnly=True,
            observations=[wire[p] for p in range(b['ply']+1)],ownMoves=own,
            turns=[{k:r[k] for k in ('ply','roots','digest','move')} for r in (a,b)])
        path=private/(stream['id']+'.json');save(path,feature);cases.append(str(path.relative_to(ROOT)))
    child=dict(plan,cases=cases);save(out/'probe-plan.json',child)
    save(out/'private-seal.json',dict(cases=cases,skipped=skipped,hashes={p:sha(ROOT/p) for p in cases},
        probePlanSha256=sha(out/'probe-plan.json'),refereeTruthUsed=False,outcomeFiltered=False))


def contracts(plan,out):
    import chess
    from benchmarks.misty_blueprint_summary.summary import aggregate,canonical_move,position_key
    fen=chess.STARTING_FEN
    rows=[dict(fen=fen,mass=.25,opponentValue=-.8),dict(fen=fen,mass=.75,opponentValue=.4)]
    a=aggregate(rows)[position_key(fen)]
    assert abs(a['mass']-1)<1e-12 and abs(a['opponentValue']-.1)<1e-12 and a['paths']==2
    assert aggregate(rows)==aggregate(rows[::-1])
    assert aggregate([dict(fen=fen,mass=0,opponentValue=1)])=={}
    b=chess.Board();b.castling_rights=0
    assert position_key(fen)!=position_key(b.fen())
    b=chess.Board();b.push_uci('e2e4');raw=b.fen(en_passant='fen');b.ep_square=None
    assert position_key(raw)!=position_key(b.fen())
    for side,fen,aliases in [(True,'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',[('e1h1','e1g1'),('e1a1','e1c1')]),
                             (False,'r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1',[('e8h8','e8g8'),('e8a8','e8c8')])]:
        for before,after in aliases:
            assert canonical_move(chess.Move.from_uci(before),chess.Board(fen)).uci()==after
    saved_paths=0
    for path in plan.get('savedSummaryEquivalence',[]):
        old=read(ROOT/path)
        assert all(position_key(p['fen'])==chess.Board(p['fen']).fen(en_passant='fen') for p in old['paths'])
        assert aggregate(old['paths'])==old['summaries']
        saved_paths+=len(old['paths'])
    save(out/'contracts.json',dict(passed=True,checks=['weighted transposition mean','order independence',
        'zero mass omitted','castling rights identity','raw en-passant identity','both-color castling aliases'],
        savedNativePathsWithExactKeyAndSummaryParity=saved_paths))


def probe(plan,index,enabled,out):
    sys.path.insert(0,str(ROOT/plan['source']/'src'))
    import chess
    import fow_rust.fow_rust as native
    from fow_chess.rules import ChessRules
    from referee import FowBoard,fow_moves,observation
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller,IdleBudgetEnumerator
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_blueprint_summary.summary import extract,position_key
    runtime=read(ROOT/plan['manifest']);assert sha(native.__file__)==runtime['nativeModuleHashes'][str(Path(native.__file__).resolve())]
    configure(runtime['stockfish'],enabled=True)
    seal=read(ROOT/plan['output']/'private-seal.json')
    assert sha(ROOT/plan['cases'][index])==seal['hashes'][plan['cases'][index]]
    feature=read(ROOT/plan['cases'][index]);side=feature['side']=='white';seed=plan['seed']+index
    c=Controller(side,seed);records=[];fingerprints=[];summary=None;last=-1
    try:
        assert not c.strategy._engine.carryover_subtree and not c.strategy._engine.structural_carry
        for turn_index,turn in enumerate(feature['turns']):
            for ply in range(last+1,turn['ply']+1):
                if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([feature['observations'][ply]])
            last=turn['ply']
            if turn_index==0:assert c.enum.digest==turn['digest']
            legal=sorted(m.uci() for m in c.history.legal_moves())
            for fen in turn['roots']:
                board=FowBoard(fen)
                assert board.turn==side and observation(board,side)==c.history.current
                assert sorted(m.uci() for m in fow_moves(board))==legal
            c.enum=IdleBudgetEnumerator(side,seed+turn_index,initial_fens=turn['roots'])
            c.strategy._engine.enumerator=c.enum;c.enum.advance(time.monotonic()+.1)
            assert c.enum.native.finished() and c.enum.size==len(set(turn['roots']))
            # Re-rooting supplies the recorded subset only; it does not reconstruct
            # the historical full belief, previous blueprint or original RNG.
            with patch.object(Path,'read_text',portable_read):
                move,row=c.play([],180.,2.,fixed_iterations=plan['iterations'])
            save(out/f'decision-{turn_index}.json',row)
            assert row['source']=='search' and not row['error'] and not row['searchInterrupted']
            assert row['iterations']==plan['iterations'] and not row['guardIncomplete']
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert set(row['roots'])==set(turn['roots']) and move.uci() in legal
            eng=c.strategy._engine;sol=eng.last_solution
            assert not eng.gadget_blueprint._vals and not eng.gadget_blueprint._reach
            fp={k:row[k] for k in ('move','roots','iterations','treeNodes','snapshot','commits')}
            fp.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},values=row['kingGuard']['values'],
                risks=row['kingGuard']['counts'],rng=repr(eng.rng.getstate()),prevValue=eng.gadget_blueprint._prev_value)
            fingerprints.append(fp)
            if turn_index==0 and enabled:
                summary=extract(eng._eq_engine,sol.root_ids,ChessRules(),side,
                    chess.Move.from_uci(feature['ownMoves'][str(turn['ply'])]),seconds=plan['maxReadoutSeconds'])
                save(out/'summary.json',summary)
                assert summary['completed'],'Atomic summary exceeded declared readout budget'
            records.append(dict(ply=turn['ply'],move=move.uci(),recordedMove=turn['move'],
                roots=len(row['roots']),seconds=row['decisionSeconds']))
        save(out/'fingerprint.json',fingerprints)
        result=dict(passed=True,cases=records,privateInputsOnly=True,defaultBlueprintEmpty=True,enabled=enabled,
            onPolicy=records[0]['move']==records[0]['recordedMove'],newGames=0,strengthEvidence=False)
        if enabled:
            keys={position_key(fen) for fen in feature['turns'][1]['roots']}
            overlap=keys & summary['summaries'].keys()
            result.update(expandedRoots=summary['expandedRoots'],summaryStates=len(summary['summaries']),
                readoutSeconds=summary['seconds'],nextRootCoverage=len(overlap),nextUniqueRoots=len(keys),
                coveredMass=sum(summary['summaries'][key]['mass'] for key in overlap))
        save(out/'result.json',result)
    finally:c.close()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--index',type=int);parser.add_argument('--enabled',action='store_true')
    parser.add_argument('--contracts',action='store_true');parser.add_argument('--output',type=Path)
    args=parser.parse_args();plan=read(args.plan)
    if args.contracts:
        sys.path.insert(0,str(ROOT/plan['source']/'src'));contracts(plan,args.output);return
    if args.index is not None:probe(plan,args.index,args.enabled,args.output);return
    with locked_job(args.plan) as job:
        job.run('contracts',[job.runtime['pythonPath'],__file__,'--plan',args.plan.resolve(),
            '--contracts','--output',job.out/'contracts'],30)
        prepare(plan,job.out);child=read(job.out/'probe-plan.json');rows=[]
        for index in range(len(child['cases'])):
            folders=[]
            for enabled in (False,True):
                label=f'{index}-'+('summary' if enabled else 'control')
                cmd=[job.runtime['pythonPath'],__file__,'--plan',job.out/'probe-plan.json','--index',index,
                    '--output',job.out/label]
                if enabled:cmd.append('--enabled')
                folders.append(job.run(label,cmd,plan['caseSeconds']))
            assert read(folders[0]/'fingerprint.json')==read(folders[1]/'fingerprint.json'),'Summary changed either solve'
            result=read(folders[1]/'result.json');rows.append(dict(index=index,**result,parityPassed=True))
        covered=sum(r['onPolicy'] and r['nextRootCoverage']>0 for r in rows)
        gate=len(rows)>=plan['minimumEligible'] and covered>=plan['minimumOnPolicyCovered']
        save(job.out/'gate.json',dict(integrityPassed=True,availabilityPassed=gate,eligibleCases=len(rows),
            onPolicyCoveredCases=covered,cases=rows,newGames=0,strengthEvidence=False,playingControllerChanged=False,
            next='Pass permits a separately registered deadline-safe summary capture/injection diagnostic; no automatic games.',
            limitations='Fixed private root subsets and128iterations with complete solves; historical recorded own action may differ from fresh choice. No full information-set or repetition-history reconstruction.'))


if __name__=='__main__':main()
