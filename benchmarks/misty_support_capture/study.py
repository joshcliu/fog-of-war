"""Four fresh diagnostic games with sealed, complete current-support snapshots.

Snapshots are taken after decisions, consume real clock time, and cannot be
used as a strength comparison. Audit labels never enter either bot process.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.host_admission import HostAdmission
from benchmarks.sketch5_parallel import hardware_gate, run_logged, save, sha
from benchmarks.misty_support_capture.adapter import digest


def read(path):
    return json.loads(Path(path).read_text())


def game(plan, index, out):
    from referee import run_match
    from benchmarks.misty_validation.contracts import command_for
    from benchmarks.misty_goal_roster.opponents import command_root
    from benchmarks.misty_goal_roster.match import closed_audit
    spec = plan['games'][index]
    roster = read(ROOT/plan['parentProtocol'])
    manifest = read(ROOT/plan['manifest'])
    candidate = dict(roster['bots']['candidate'])
    candidate.update(adapter='benchmarks/misty_support_capture/adapter.py',
        flags=['--support-capture', '--capture-turns', ','.join(map(str, plan['captureTurns'])),
               *candidate['flags']])
    opponent = roster['bots'][spec['opponent']]
    paths = [out/'candidate.jsonl', out/'opponent.jsonl']
    commands = [command_for(ROOT, candidate, manifest, spec['seed'], paths[0]),
        command_for(command_root(roster, spec['opponent'], opponent), opponent,
                    manifest, spec['seed']+1000000, paths[1])]
    ordered = commands if spec['color']=='white' else commands[::-1]
    names = ['Combined parent with passive capture', opponent['label']]
    if spec['color']=='black': names.reverse()
    save(out/'commands.json', ordered)
    start = time.monotonic()
    replay = run_match(*ordered, base=plan['clock']['base'], increment=plan['clock']['increment'],
        max_plies=plan['clock']['maxPlies'], white_name=names[0], black_name=names[1])
    save(out/'replay.json', replay)
    result = replay['result']
    score = None if result=='*' else .5 if result=='1/2-1/2' else float(
        result==('1-0' if spec['color']=='white' else '0-1'))
    summary = dict(**spec, score=score, result=result, reason=replay['reason'],
        failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start, strengthEvidence=False)
    save(out/'summary.json', summary)  # Preserve failures before checking.
    rows = [[json.loads(s) for s in path.read_text().splitlines()] if path.exists() else [] for path in paths]
    checked = closed_audit(replay, rows, summary, [candidate, opponent], plan['clock'])
    captured = []
    for own_turn, row in enumerate(rows[0], 1):
        if own_turn not in plan['captureTurns']:
            assert 'supportCapture' not in row
            continue
        meta = row['supportCapture']; path = Path(meta['path'])
        assert path.resolve().is_relative_to((out/'candidate.support').resolve())
        assert sha(path)==meta['sha256'] and meta['ownTurn']==own_turn
        raw = gzip.decompress(path.read_bytes())
        assert hashlib.sha256(raw).hexdigest()==meta['payloadSha256']
        payload = json.loads(raw)
        original = {k:v for k,v in row.items() if k!='supportCapture'}
        assert payload['decision']==original and digest(original)==meta['decisionSha256']
        assert payload['observation']==replay['frames'][row['ply']][spec['color']]
        assert payload['chosen']==replay['frames'][row['ply']+1]['move']
        assert payload['ownTurn']==own_turn and payload['stateUnchanged']
        assert not payload['refereeTruthIncluded'] and not payload['strengthEvidence']
        assert len(payload['retainedFens'])==meta['worlds']==row['currentWorlds']
        captured.append(dict(ownTurn=own_turn, ply=row['ply'], worlds=meta['worlds'],
            path=str(path.relative_to(ROOT)), sha256=meta['sha256'],
            copySeconds=meta['copySeconds'], sampleLoggingSeconds=meta['sampleLoggingSeconds']))
    assert len(captured)==sum(t<=len(rows[0]) for t in plan['captureTurns'])
    save(out/'audit.json', dict(passed=True, privateClockAudit=checked,
        captures=captured, captureCount=len(captured), strengthEvidence=False))


def attribution(plan, out):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome, position_key
    def material(b, side):
        return sum(v*(len(b.pieces(p,side))-len(b.pieces(p,not side)))
                   for p,v in [(1,100),(2,320),(3,330),(4,500),(5,900)])
    results = []
    for i, spec in enumerate(plan['games']):
        folder = ROOT/plan['output']/f'game-{i}'
        replay = read(folder/'replay.json'); checked = read(folder/'audit.json')
        truth = [FowBoard()]
        for frame in replay['frames'][1:]:
            b = truth[-1].copy(stack=False); b.push(chess.Move.from_uci(frame['move'])); truth.append(b)
        for capture in checked['captures']:
            path = ROOT/capture['path']; assert sha(path)==capture['sha256']
            payload = json.loads(gzip.decompress(path.read_bytes()))
            ply = payload['ply']; side = spec['color']=='white'
            own = chess.Move.from_uci(payload['chosen'])
            next_reply = chess.Move.from_uci(replay['frames'][ply+2]['move']) if ply+2<len(truth) else None
            role = truth[ply+1].piece_at(next_reply.from_square) if next_reply else None
            sets = [('search', set(payload['searchFens']))]
            sets += [(f"sample-{j}:{s['caller']}", set(s['fens'])) for j,s in enumerate(payload['samples'])]
            totals = {name:dict(worlds=len(fs), actualPiecesAndTurn=0, actualReply=0, kingDanger=0)
                      for name,fs in sets}
            totals['retained'] = dict(worlds=len(payload['retainedFens']), actualPiecesAndTurn=0,
                                      actualReply=0, kingDanger=0)
            expected_board = truth[ply].board_fen()
            for fen in payload['retainedFens']:
                b = FowBoard(fen)
                assert b.turn==side and observation(b,side)==payload['observation']
                assert own in fow_moves(b)
                actual_board = b.board_fen()==expected_board
                b.push(own)
                terminal = outcome(b, Counter({position_key(b):1}))
                danger = bool(terminal and terminal[1]=='King capturable')
                represented = bool(next_reply and terminal is None and
                    b.piece_at(next_reply.from_square)==role and next_reply in fow_moves(b))
                for name in ['retained', *[name for name,fs in sets if fen in fs]]:
                    totals[name]['actualPiecesAndTurn'] += actual_board
                    totals[name]['actualReply'] += represented
                    totals[name]['kingDanger'] += danger
            results.append(dict(game=index_label(spec), ply=ply, ownTurn=payload['ownTurn'],
                chosen=payload['chosen'], source=payload['decision']['source'],
                retainedCoverage=payload['endpoint']['coverage'],
                actualReply=next_reply.uci() if next_reply else None,
                netMaterialDeltaCp=material(truth[ply+2],side)-material(truth[ply],side) if next_reply else None,
                finalGameScore=read(folder/'summary.json')['score'], sets=totals,
                copySeconds=capture['copySeconds']))
    categories = Counter()
    for r in results:
        full, sample = r['sets']['retained'], r['sets']['search']
        if not full['worlds']: label='empty-retained-support'
        elif r['actualReply'] is None: label='no-next-reply'
        elif not full['actualReply']: label='reply-absent-from-retained-support'
        elif not sample['actualReply']: label='reply-retained-but-absent-from-search'
        else: label='reply-in-search'
        r['classification'] = label; categories[label] += 1
    save(out/'attribution.json', dict(passed=True, snapshots=len(results),
        classifications=dict(categories), rows=results, strengthEvidence=False,
        limitations=plan['limitations']))


def index_label(spec):
    return f"{spec['opponent']}-{spec['seed']}-{spec['color']}"


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--stage', choices=('contracts', 'game', 'attribute'))
    p.add_argument('--index', type=int); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = read(a.plan)
    if a.stage:
        if a.stage=='contracts':
            from benchmarks.misty_support_capture.contracts import run
            save(a.output/'result.json', run(plan, a.output))
        elif a.stage=='game': game(plan, a.index, a.output)
        else: attribution(plan, a.output)
        return
    assert plan['status']=='registered'
    out = ROOT/plan['output']; out.mkdir(parents=True, exist_ok=False)
    state = dict(status='waiting for compute', attempts=[], games=[], strengthEvidence=False)
    def record(**kw):
        state.update(kw, checkedAt=datetime.now(timezone.utc).isoformat()); save(out/'progress.json',state)
    record()
    try:
        with compute_slot(plan['id']) as fd:
            def verify():
                for name,d in plan['hashes'].items(): assert sha(ROOT/name)==d, name
                for path in [plan['manifest'], plan['candidateManifest']]:
                    data=read(ROOT/path)
                    for name,d in data.get('hashes',data.get('expectedFilesSha256',{})).items():
                        assert sha(ROOT/name)==d, name
                from benchmarks.misty_goal_roster.opponents import verify as verify_opponents
                parent=read(ROOT/plan['parentProtocol'])
                verify_opponents(parent, read(ROOT/parent['roster'])['localProvenanceAudit']['filesSha256'])
                for name,d in parent['frozenOpponentFiles'].items(): assert sha(ROOT/name)==d, name
            verify(); save(out/'protocol.json',plan); save(out/'hardware.json',hardware_gate())
            for name in plan['hashes']:
                if name.startswith('benchmarks/'):
                    dest=out/'source-snapshot'/name; dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            runtime=read(ROOT/plan['manifest'])
            admission=HostAdmission(plan['hostAdmission'],plan['resources']['cpuAffinity'],out/'host-admission')
            def run(label, stage, seconds, index=None):
                verify(); record(status='waiting for host admission',active=None,pending=label)
                admission.wait(label)
                command=[runtime['python'], ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',
                    runtime['python'],__file__,'--plan',a.plan.resolve(),'--stage',stage,'--output',out/label]
                if index is not None: command += ['--index',str(index)]
                attempt=dict(id=label,status='running');state['attempts'].append(attempt)
                record(status='running',active=label,pending=None)
                try:
                    result=run_logged(command,out/label,0,timeout=seconds,slot_fd=fd)
                    attempt.update(result,status='completed' if result['returncode']==0 else 'failed')
                except BaseException as exc:
                    attempt.update(status='failed',error=repr(exc)); raise
                finally:
                    summary=out/label/'summary.json'
                    if summary.exists(): state['games'].append(read(summary))
                    record(active=None)
                assert result['returncode']==0 and result['peakProcessTreeRssBytes']<6*1024**3
                verify()
            run('contracts','contracts',120)
            assert read(out/'contracts/result.json')['passed']
            for i in range(len(plan['games'])): run(f'game-{i}','game',plan['gameWallSeconds'],i)
            run('attribute','attribute',plan['analysisWallSeconds'])
            result=read(out/'attribute/attribution.json')
            save(out/'gate.json',dict(passed=True,captureCount=result['snapshots'],
                classifications=result['classifications'],completedGames=len(state['games']),
                strengthEvidence=False,defaultChanged=False,advancement=False,
                next='Inspect all labels, missing endpoints and telemetry costs; any candidate needs a new protocol.'))
            record(status='completed; diagnostic only')
    except BaseException as exc:
        record(status='failed; preserve evidence',error=repr(exc));raise


if __name__=='__main__': main()
