"""Isolated preflight probes. Only the remote runner owns the compute lock."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.misty_royal_priority.policy import select, installed
from benchmarks.misty_soft_selection.guard_contract import audit_row


def configure(m):
    from benchmarks.misty_resolve_throughout.configuration import configure as parent
    parent(m['stockfish'], enabled=True)


def contracts(m, a):
    configure(m)
    import chess
    import fow_bounded as rt
    rt.ENABLE_KING_GUARD = rt.ENABLE_DEADLINE_CONTRACT = True
    capture, escape, other = map(chess.Move.from_uci, ('g1f2', 'g1h2', 'g1h1'))
    legal = (capture, escape, other)
    base = dict(completed=True, endpoint=60, digest='private-fixture', worlds=51,
        counts={capture.uci(): [51, 5], escape.uci(): [51, 0], other.uci(): [51, 0]},
        values={capture.uci(): .67, escape.uci(): -.624, other.uci(): -.730})
    checks = []

    def check(name, guard, expected, moves=legal):
        before = deepcopy(guard)
        actual, note = select(capture, moves, guard, 60, 'private-fixture')
        assert actual == expected, name
        assert guard == before, 'Policy mutated its input table'
        checks.append(dict(name=name, output=actual.uci(), note=note))

    check('sacrifice material for sampled king survival', base, escape)
    g = deepcopy(base); g['counts'][capture.uci()] = [51, 2]
    check('below threshold retains active move', g, capture)
    g = deepcopy(base); g['worlds'] = 20
    g['counts'] = {capture.uci(): [20, 1], escape.uci(): [20, 0], other.uci(): [20, 0]}
    check('exact preexisting five percent threshold', g, escape)
    g = deepcopy(base); g['counts'][capture.uci()] = [51, 0]
    check('safe winning capture unchanged', g, capture)
    g = deepcopy(base); g['counts'][escape.uci()] = g['counts'][other.uci()] = [51, 1]
    check('unavoidable modeled risk unchanged', g, capture)
    g = deepcopy(base); g['completed'] = False
    check('incomplete table unchanged', g, capture)
    g = deepcopy(base); g['counts'][capture.uci()] = [50, 5]
    check('unsupported input unchanged', g, capture)
    g = deepcopy(base); g['counts'][escape.uci()] = [50, 0]
    check('unsupported alternative excluded', g, other)
    check('private illegality excludes alternative', base, other, (capture, other))
    g = deepcopy(base); g['values'][escape.uci()] = float('nan')
    actual, _ = select(capture, legal, g, 60, 'private-fixture')
    assert actual == other; checks.append(dict(name='nonfinite value excluded'))
    g = deepcopy(base); g['digest'] = 'old'
    try:
        select(capture, legal, g, 60, 'private-fixture')
    except ValueError:
        checks.append(dict(name='stale table rejected'))
    else:
        raise AssertionError('Accepted stale risk table')
    snapshot = SimpleNamespace(endpoint=60, digest='private-fixture')
    enum = SimpleNamespace(snapshot=snapshot,
        validate=lambda s: s is snapshot or (_ for _ in ()).throw(ValueError('stale snapshot')))
    original = rt.finish_king_guard
    with rt.Turn(time.monotonic() + 2, time.monotonic() + 1, 60, snapshot.digest) as turn:
        turn.legal_moves = legal; turn.enumerator = enum; turn.king_guard = deepcopy(base)
        rt.remember_move(capture, 'fixture-complete')
        with installed(rt, False):
            assert rt.finish_king_guard is original
            assert rt.retained_move() == capture
        turn.deadline = turn.search_deadline = time.monotonic() - 1
        with installed(rt, True):
            assert rt.retained_move() == escape
            assert turn.king_guard['royalPriority']['changed']
            assert rt.finish_king_guard(escape) == escape
        assert rt.finish_king_guard is original
    checks.append(dict(name='expired-turn retained move uses complete table without new work'))
    return dict(passed=True, checks=checks, strengthEvidence=False)


def fixed(m, a):
    configure(m)
    import chess
    import fow_bounded as rt
    from benchmarks.misty_royal_priority.adapter import ParentController
    from benchmarks.misty_bridge.adapter import decode
    from benchmarks.misty_tree_refinement.trace import policy_record
    case = json.loads(a.case.read_text())
    c = ParentController(case['side'] == 'white', a.seed)
    try:
        endpoint = 4 if case['side'] == 'white' else 3
        for event in case['events'][:endpoint+1]:
            if event['kind'] == 'own':
                c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic() + 20)
        assert c.enum.native.finished() and c.enum.size > 0
        legal = c.history.legal_moves(); _, pieces = decode(c.history.current)
        e, s = c.strategy._engine, c.strategy
        with rt.Turn(time.monotonic()+60, time.monotonic()+50, len(c.enum.events), c.enum.digest) as turn:
            turn.legal_moves = tuple(legal); turn.enumerator = c.enum; turn.perspective = c.side
            turn.private_king = next(k for k,v in pieces.items() if v == chess.Piece(chess.KING,c.side))
            with installed(rt, a.mode == 'on'):
                before = e.choose_move(iterations=8, time_budget_seconds=None,
                    i_sample_size=s._i_sample_size, max_actions=s._max_actions, kluss_k=s._kluss_k,
                    use_rust_eq=s._use_rust_eq, use_rust_tree=s._use_rust_tree)
                move = rt.finish_king_guard(before)
            assert move in legal and turn.king_guard['completed']
            assert not turn.interrupted and e.last_solution.iterations == 8
            return dict(passed=True, result=dict(move=move.uci(), before=before.uci(),
                solution=policy_record(e.last_solution), roots=e.last_root_fens,
                rng=repr(e.rng.getstate()), counts=turn.king_guard['counts'],
                values=turn.king_guard['values'], digest=c.enum.digest), mode=a.mode)
    finally:
        c.close()


def private(m, a):
    from benchmarks.misty_supervised.validate import validate
    from benchmarks.misty_royal_priority.adapter import ParentController, Controller
    case = json.loads(a.case.read_text()); count = validate(case)
    configure(m)
    import chess
    c = (Controller if a.mode == 'on' else ParentController)(case['side'] == 'white', a.seed)
    pending, rows = [], []
    a.output.mkdir(parents=True, exist_ok=False)
    try:
        with (a.output/'decisions.jsonl').open('x') as stream:
            for event in case['events']:
                if event['kind'] == 'own':
                    c.own = chess.Move.from_uci(event['ownMove'])
                pending.append(event['observation'])
                if 'clock' not in event:
                    continue
                move,row = c.play(pending,event['clock'],case['increment']);pending.clear()
                stream.write(json.dumps(row)+'\n');stream.flush();rows.append(row)
                assert move in c.history.legal_moves()
                assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
                assert row['virtualBytes'] < 6*1024**3 and row['treeNodes'] <= 8192
                assert bool(row.get('royalPriorityEnabled')) == (a.mode == 'on')
                audit_row(row)
        assert len(rows) == count
        report = dict(passed=True, decisions=count, emergencies=sum(r['source']=='emergency' for r in rows),
            overrides=sum(bool((r.get('kingGuard') or {}).get('royalPriority',{}).get('changed')) for r in rows),
            maxOverrun=max(r['decisionSeconds']-r['budgetSeconds'] for r in rows),strengthEvidence=False)
        (a.output/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
        return report
    finally:
        c.close()


def wire(m, a):
    from referee import Bot, FowBoard, fow_moves, observation
    import chess
    a.output.mkdir(parents=True, exist_ok=False)
    metrics = a.output/'metrics.jsonl'
    if a.mode == 'incumbent':
        command = [str(ROOT/'results/sketch5-2026-10-25/incumbent/reference/assets/obscuro'),
            '--mode','research','--seconds','1','--worlds','256','--capacity','1000000',
            '--retained-worlds','4096','--recovery-checkpoints','0','--seed',str(a.seed),
            '--metrics',str(metrics)]
    else:
        entry = 'misty_resolve_throughout' if a.mode == 'parent' else 'misty_royal_priority'
        command = [m['python'],str(ROOT/'benchmarks'/entry/'adapter.py'),
            '--bounded','--king-guard','--deadline-contract','--coalesced-kluss','--resolve-throughout',
            '--seed',str(a.seed),'--stockfish',m['stockfish'],'--metrics',str(metrics)]
        if a.mode == 'on': command.append('--royal-priority')
    report = dict(command=command,mode=a.mode,color=a.color,passed=False,strengthEvidence=False)
    bot = None
    try:
        start = time.monotonic(); side = a.color == 'white'
        bot = Bot(command,side,180.,2.)
        report['startupSeconds'] = time.monotonic()-start
        assert report['startupSeconds'] <= 2., 'Startup responsiveness margin failed; no retry'
        if not a.startup_only:
            board = FowBoard();views=[observation(board,side)];bot.observe(views[-1],0)
            if not side:
                board.push(chess.Move.from_uci('e2e4'))
                views.append(observation(board,side));bot.observe(views[-1],1)
            move,charged = bot.move(180.)
            assert move in {v.uci() for v in fow_moves(board)}
            report.update(move=move,chargedSeconds=charged,privateInputs=views)
        report['protocol']=bot.protocol_snapshot();bot.close();bot=None
        if not a.startup_only:
            rows = [json.loads(s) for s in metrics.read_text().splitlines()];assert len(rows)==1
            row=rows[0];report['metrics']=row
            assert row['move']==move and row['source']!='emergency'
            assert row['inputClockSeconds']==180 and row['budgetSeconds']==5
            assert row['decisionSeconds'] <= row['budgetSeconds']+.1
            assert row['decisionSeconds'] <= charged+.002
            assert row['virtualBytes'] < 6*1024**3 and row['treeNodes']<=8192
            assert bool(row.get('royalPriorityEnabled')) == (a.mode=='on')
            audit_row(row)
        report['passed']=True
        return report
    except BaseException as error:
        report['error']=repr(error);raise
    finally:
        if bot is not None:bot.close()
        (a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')


def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--kind',choices=('contracts','fixed','private','wire'),required=True)
    p.add_argument('--mode',choices=('parent','off','on','incumbent'),default='off')
    p.add_argument('--case',type=Path);p.add_argument('--seed',type=int)
    p.add_argument('--output',type=Path);p.add_argument('--color',choices=('white','black'),default='white')
    p.add_argument('--startup-only',action='store_true');a=p.parse_args()
    m=json.loads(a.manifest.read_text())
    print(json.dumps(globals()[a.kind](m,a),sort_keys=True),flush=True)


if __name__=='__main__':main()
