"""Preregistered private-input mechanism checks; never a strength score."""
import argparse
from dataclasses import replace
import json
import os
from pathlib import Path
import random
import runpy
import subprocess
import sys
import time
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_bounded.adapter import configure,LedgerEnumerator,Controller

def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path);p.add_argument('--manifest',type=Path);p.add_argument('--output',type=Path)
    a=p.parse_args();plan=json.loads(a.plan.read_text());manifest=json.loads(a.manifest.read_text());out=a.output
    out.mkdir(parents=True,exist_ok=False);configure(manifest['stockfish'])
    import chess,fow_rust,fow_bounded as runtime
    from fow_chess.observation import observation_from_transition,Observation
    from fow_chess.p_enum.enumerator import PEnumerator
    from benchmarks.misty_bridge.adapter import PrivateHistory,decode
    from referee import Bot,INITIALIZATION_SECONDS
    checks=[];overshoots=[]
    def save(name,x):(out/name).write_text(json.dumps(x,indent=2)+'\n')
    def record(name,**kw):
        checks.append(dict(name=name,passed=True,**kw));save('checks.json',checks)
    def finish(e):
        e.advance(time.monotonic()+10)
        assert e.native.finished(),e.native.stats()
    try:
        # The default executable path must not silently enable the experiment.
        class Delegated(Exception):pass
        argv=['adapter.py','--seed','1130101','--stockfish',manifest['stockfish'],'--metrics','unused']
        with patch.object(sys,'argv',argv),patch('os.execv',side_effect=Delegated) as call:
            try:runpy.run_path(str(ROOT/'benchmarks/misty_bounded/adapter.py'),run_name='__main__')
            except Delegated:pass
            else:raise AssertionError('default enabled candidate')
            assert call.call_args.args[1]==[sys.executable,str(ROOT/'benchmarks/misty_bridge/adapter.py'),*argv[1:]]
        record('default-off exact delegation')
        assert runtime.budget(180,2)==5 and runtime.budget(60,2)==2.6
        assert runtime.budget(.1,2)<=.09+1e-12
        record('whole-turn allowance')

        # Enumerate every legal move in six registered small complete boards,
        # from both players' perspectives, including EP, castling and promotion.
        comparisons=0
        for fen in plan['syntheticFens']:
            board=chess.Board(fen)
            for move in list(board.pseudo_legal_moves):
                nxt=board.copy();nxt.push(move)
                for side in (False,True):
                    obs=observation_from_transition(board,nxt,side)
                    exact=PEnumerator(side,starting_board=board,use_rust_state=True)
                    e=LedgerEnumerator(side,1130101,[fen])
                    if board.turn==side:
                        exact.update_own_move(move,obs);e.update_own_move(move,obs)
                    else:exact.update_opp_move(obs);e.update_opp_move(obs)
                    before=e.native.stats();assert e.native.advance(0.,4096)==0 and before==e.native.stats()
                    # Force interruption within expansion, then resume it.
                    e.native.advance(1.,1);finish(e)
                    assert e.positions==exact.positions,(fen,move.uci(),side)
                    comparisons+=1
        record('exhaustive one-ply support parity, EP/castling/promotion, interruption',comparisons=comparisons)

        # New observations while DFS and transfer are unfinished. Full collector
        # still advances through all successors rather than absorbing the cursor.
        case=json.loads((ROOT/plan['regressionCase']).read_text());events=case['events'][:9]
        h=PrivateHistory(True);e=LedgerEnumerator(True,1130102);exact=PEnumerator(True,use_rust_state=True)
        for event in events:
            obs=h.accept(event['observation'])
            if event['kind']=='initial':continue
            if event['kind']=='own':
                m=chess.Move.from_uci(event['ownMove']);e.update_own_move(m,obs);exact.update_own_move(m,obs)
            else:e.update_opp_move(obs);exact.update_opp_move(obs)
            e.native.advance(.001,1)
        finish(e);assert e.positions==exact.positions
        stale=e.snapshot
        try:e.validate(replace(stale,digest='wrong'))
        except ValueError:pass
        else:raise AssertionError('accepted corrupt digest')
        record('multiple queued observations, unfinished transfer, own FIFO, stale digest',worlds=e.size)
        full=LedgerEnumerator(True,1130103,capacity=2);h=PrivateHistory(True)
        for event in events[:3]:
            obs=h.accept(event['observation'])
            if event['kind']=='own':full.update_own_move(chess.Move.from_uci(event['ownMove']),obs)
            elif event['kind']=='opponent':full.update_opp_move(obs)
        finish(full);assert full.size<=2 and full.native.stats()[4]
        assert full.native.stats()[7]>full.size
        record('full collector completes despite retention',stats=full.native.stats())
        old=full.snapshot
        full.update_opp_move(Observation(chess.SquareSet(),{}))
        try:full.validate(old)
        except ValueError:pass
        else:raise AssertionError('accepted old endpoint')
        finish(full);assert full.size==0
        record('missing support is explicit, no stale publication')

        # The production cap is exercised, not extrapolated from a tiny pool.
        prefix='4k3/8/8/8/8/8/8/4K3 w - - 0 '
        large=fow_rust.BoundedBelief([prefix+str(i+1) for i in range(262144)],True,262144,1130104)
        assert large.size()==262144
        virtual=int(Path('/proc/self/statm').read_text().split()[0])*os.sysconf('SC_PAGE_SIZE')
        assert virtual<6*1024**3,virtual
        record('full262144 pool allocation below6GiB',virtualBytes=virtual)
        del large
        terminal=Controller.__new__(Controller);terminal.history=PrivateHistory(True)
        terminal.history.current='-'*64;terminal.history.ply=99
        assert terminal.play([],20,2)[0] is None
        record('terminal empty legal set emits no invented action')

        # A stalled evaluator must abort without inventing a value or blocking.
        child=subprocess.Popen([sys.executable,'-c','import time;time.sleep(30)'],stdout=subprocess.PIPE)
        try:
            reader=runtime.DeadlineReader(child.stdout,child);start=time.monotonic()
            with runtime.Turn(start+.1,start+.01,0,'stall'):
                try:next(reader)
                except runtime.BudgetExpired:pass
                else:raise AssertionError('stall not cancelled')
            overshoots.append(max(0.,time.monotonic()-start-.01));child.wait(timeout=1)
        finally:
            if child.poll() is None:child.kill();child.wait()
        record('Stockfish stall cancellation, no fake leaf')

        # No tree proxy/deadline may change fixed-work semantics when not binding.
        old=json.loads((ROOT/plan['upstreamManifest']).read_text())
        outputs=[]
        for label,python,extra in [('upstream',old['python'],[]),('patched-off',sys.executable,[]),('bounded',sys.executable,['--bounded'])]:
            cmd=[python,str(ROOT/'benchmarks/misty_bounded/probe.py'),'--stockfish',manifest['stockfish'],
                 '--case',str(ROOT/plan['regressionCase']),'--seed',str(plan['diagnosticSeed']),*extra]
            r=subprocess.run(cmd,capture_output=True,text=True,timeout=120)
            (out/(label+'.stdout')).write_text(r.stdout);(out/(label+'.stderr')).write_text(r.stderr)
            assert r.returncode==0,(label,r.stderr[-1500:])
            outputs.append(json.loads(r.stdout.strip().splitlines()[-1]))
        for key in ('move','roots','iterations','policy','treeNodes'):
            assert outputs[0][key]==outputs[1][key]==outputs[2][key],(key,[x[key] for x in outputs])
        record('identical-support/root fixed-work128 parity and patched-default-off parity')

        startups=[]
        for i in range(plan['startupTrials']):
            metrics=out/f'startup-{i}.jsonl';start=time.monotonic()
            bot=Bot([sys.executable,str(ROOT/'benchmarks/misty_bounded/adapter.py'),'--bounded',
                '--seed',str(plan['diagnosticSeed']+i),'--stockfish',manifest['stockfish'],'--metrics',str(metrics)],
                i%2==0,180,2,initialization_timeout=INITIALIZATION_SECONDS)
            try:startups.append(time.monotonic()-start)
            finally:bot.close()
            save('startup-times.json',startups)
        record('32 startups under unchanged referee deadline',seconds=startups)

        histories=[]
        for file in plan['privateCases']:
            data=json.loads((ROOT/file).read_text());side=data['perspective']=='white'
            e=LedgerEnumerator(side,plan['diagnosticSeed']);h=PrivateHistory(side);rows=[]
            for event in data['events']:
                obs=h.accept(event['observation'])
                if event['kind']=='initial':continue
                if event['kind']=='own':e.update_own_move(chess.Move.from_uci(event['ownMove']),obs)
                else:e.update_opp_move(obs)
                if (h.ply%2==0)==side:
                    for sl in e.advance(time.monotonic()+1.):overshoots.append(max(0.,sl['seconds']-sl['allowance']))
                    for fen in e.native.get_by_index(random.Random(1130101+h.ply).sample(range(e.size),min(32,e.size))):
                        from fow_chess.visibility import visible_squares,piece_map_for_squares
                        b=chess.Board(fen);vis=visible_squares(b,side)
                        assert b.turn==side and vis==obs.visibility_mask and piece_map_for_squares(b,vis)==obs.visible_pieces
                    s=e.native.stats();assert s[0]<=262144 and s[1]<=262144 and s[2]<=1001
                    rows.append(dict(ply=h.ply,size=e.size,stats=s,coverage=e.snapshot.coverage))
                    save(data['id']+'.json',rows)
            histories.append(dict(id=data['id'],turns=len(rows),unavailable=sum(x['size']==0 for x in rows),
                healthyUnavailable=sum(x['size']==0 for x in rows if x['ply']<=12)))
            save('historical-summary.json',histories)
        record('historical private observations audited',histories=histories)

        # Exercise complete adapter decisions at low and normal clocks. Saved own
        # moves are private inputs; replay decisions do not change these histories.
        decisions=[]
        for clock in plan['clockMatrix']:
            c=Controller(True,plan['diagnosticSeed'])
            try:
                for event in events:
                    if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
                    c.accept([event['observation']])
                move,row=c.play([],clock,2.)
                assert move in c.history.legal_moves()
                assert row['virtualBytes']<6*1024**3
                overshoots.append(max(0.,row['decisionSeconds']-row['budgetSeconds']))
                decisions.append(row);save('decision-matrix.json',decisions)
            finally:c.close()
        ordered=sorted(overshoots);p99=ordered[min(len(ordered)-1,int(.99*len(ordered)))];maximum=max(ordered)
        turns=sum(x['turns'] for x in histories);unavailable=sum(x['unavailable'] for x in histories)
        gate=dict(passed=p99<=.025 and maximum<=.1 and unavailable/max(1,turns)<=.05
            and not any(x['healthyUnavailable'] for x in histories),
            checks=len(checks),currentEndpointRate=1-unavailable/max(1,turns),overshootP99=p99,overshootMax=maximum,
            startups=len(startups),strengthEvidence=False)
        save('gate.json',gate)
        if not gate['passed']:raise RuntimeError('mechanism gate failed; no strength games')
    except BaseException as error:
        save('failure.json',dict(error=repr(error),checksCompleted=len(checks),strengthGamesAuthorized=False))
        raise

if __name__=='__main__':main()
