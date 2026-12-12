"""Protocol isolation and realistic multi-turn cancellation regressions."""
import json,math,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]


def run(plan,out,manifest):
    import chess,fow_bounded as runtime
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval,_FaithfulUCIClient
    script=out/'fake-uci'
    script.write_text('#!'+sys.executable+'\n'+'''import sys
n=0
for line in sys.stdin:
 c=line.strip()
 if c=='uci':print('uciok',flush=True)
 elif c=='isready':print('readyok',flush=True)
 elif c.startswith('go'):
  n+=1
  if n>1:
   print('info depth 1 score cp 42 pv d2d4',flush=True)
   print('bestmove d2d4',flush=True)
 elif c=='stop':
  print('info depth 1 score cp 999 pv e2e4',flush=True)
  print('bestmove e2e4',flush=True)
 elif c=='quit':break
''');script.chmod(0o700)
    leaf=StockfishLeafEval(path=script,use_lean=True)
    pid=leaf._engine.p.pid
    try:
        start=time.monotonic()
        with runtime.Turn(start+.1,start+.02,0,'cancelled-leaf'):
            try:leaf.evaluate(chess.Board(),chess.WHITE)
            except runtime.BudgetExpired:pass
            else:raise AssertionError('expected incomplete evaluation')
        reader=leaf._engine.p.stdout
        assert reader.pending and reader.stops==1 and not leaf._eval_cache
        # No time to drain on this turn: pending response survives, no new go.
        with runtime.Turn(time.monotonic()-1,time.monotonic()-1,0,'defer-drain'):
            try:leaf.evaluate(chess.Board(),chess.WHITE)
            except runtime.BudgetExpired:pass
            else:raise AssertionError('expired request accepted')
        assert reader.pending and reader.hard_kills==0
        with runtime.Turn(time.monotonic()+1,time.monotonic()+.9,0,'new-request'):
            result=leaf.evaluate(chess.Board(),chess.WHITE)
        assert result==math.tanh(42/leaf.tanh_scale_cp)  # never stale999
        assert not reader.pending and reader.drains==1 and leaf.restart_count==0
        assert leaf._engine.p.pid==pid and leaf._engine.p.poll() is None
    finally:leaf.close()
    # A true nonresponsive stop must still be killed after the50ms drain cap.
    stalled=out/'stalled-uci'
    stalled.write_text(script.read_text().replace("elif c=='stop':", "elif c=='ignored-stop':"));stalled.chmod(0o700)
    client=_FaithfulUCIClient(str(stalled),1,1)
    try:
        with runtime.Turn(time.monotonic()+.1,time.monotonic()+.02,0,'stall'):
            try:client.single_eval(chess.STARTING_FEN)
            except runtime.BudgetExpired:pass
            else:raise AssertionError('stall returned value')
        begin=time.monotonic()
        with runtime.Turn(begin+1,begin+.9,0,'stalled-drain'):
            try:client.single_eval(chess.STARTING_FEN)
            except runtime.BudgetExpired:pass
            else:raise AssertionError('stalled drain accepted')
        assert time.monotonic()-begin<.15 and client.p.stdout.hard_kills==1
        client.p.wait(timeout=1)
    finally:client.close()
    # Real Stockfish cancellation stress: deeper searches only in this test,
    # followed by ordinary depth1 requests on the same PID. Production stays1.
    client=_FaithfulUCIClient(manifest['stockfish'],1,1);pid=client.p.pid;cancellations=0;stress=[]
    try:
        for i in range(8):
            client._leaf_depth=30
            begin=time.monotonic()
            with runtime.Turn(begin+.1,begin+.005,0,'real-stop'):
                try:client.single_eval(chess.STARTING_FEN)
                except runtime.BudgetExpired:cancellations+=1
            client._leaf_depth=1
            with runtime.Turn(time.monotonic()+1,time.monotonic()+.9,0,'real-drain'):
                value=client.single_eval(chess.STARTING_FEN)
            assert value is not None and client.p.pid==pid and client.p.poll() is None
            assert not client.p.stdout.pending and client.p.stdout.hard_kills==0
            stress.append(dict(cycle=i,value=value,stops=client.p.stdout.stops,drains=client.p.stdout.drains))
        assert cancellations>=4 and client.p.stdout.stops==client.p.stdout.drains
    finally:client.close()
    (out/'uci-stress.json').write_text(json.dumps(stress,indent=2)+'\n')
    from benchmarks.misty_uci.sequence_probe import run as replay
    rows=replay(plan,'benchmarks.misty_uci',manifest['stockfish'],out/'sequence.jsonl')
    baseline=list(map(json.loads,(out.parent/'baseline-sequence.jsonl').read_text().splitlines()))
    assert [(r['case'],r['ply']) for r in rows]==[(r['case'],r['ply']) for r in baseline]
    def sf_errors(rs):return sum(r['source']=='emergency' and r['error'] is not None and 'Stockfish' in r['error'] for r in rs)
    before=sf_errors(baseline);after=sf_errors(rows)
    validation_before=sum(r['source']=='emergency' for r in baseline if r['group']=='validation')
    validation_after=sum(r['source']=='emergency' for r in rows if r['group']=='validation')
    overshoots=[max(0.,r['decisionSeconds']-r['budgetSeconds']) for r in rows]
    assert all(r['virtualBytes']<6*1024**3 for r in rows)
    gate=dict(passed=before>=1 and after<=before/2 and validation_after<=validation_before,
        realStopCycles=cancellations,baselineEvaluatorEmergencies=before,candidateEvaluatorEmergencies=after,
        validationEmergencyBefore=validation_before,validationEmergencyAfter=validation_after,
        decisions=len(rows),strengthEvidence=False)
    (out/'uci-comparison.json').write_text(json.dumps(gate,indent=2)+'\n')
    return gate,overshoots
