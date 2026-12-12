"""Recount the playing test and classify hidden attacks in the accepted games."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import referee
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import sha, stats
from benchmarks.rc1_reply_posterior.match_review import timing
from benchmarks.v5_deadline_reserve.study import read


SIDES = ('white', 'black')


def verify_sources(out, plan):
    build = read(out / 'build.json')
    assert sha(out / 'brain') == build['binary']
    for name, digest in build['sources'].items():
        assert sha(out / 'sources' / name) == digest, name
    for key in ('reserveBrain', 'original'):
        name = plan[key]
        assert sha(ROOT / name) == plan['remoteHashes'][name], name
    with ZipFile(ROOT / 'dist/fogitos-deadline-reserve-rc1.zip') as z:
        assert hashlib.sha256(z.read('bin/stockfish14')).hexdigest() == plan['remoteHashes'][plan['stockfish']]
    for name, digest in plan['hashes'].items():
        assert sha(ROOT / name) == digest, name
    assert read(out / 'protocol.json') == read(ROOT / 'benchmarks/plans' / (out.name + '.json'))
    q = read(out / 'qualification.json')
    assert q['parity']['candidate'] == q['parity']['reserve'] and q['parity']['candidate']
    assert q['deadline']['resumedMove'] and q['deadline']['positions'] > 0


def classify_attacks(game):
    """Truth is used only after the game. Count threatened turns including successful defenses."""
    board = referee.FowBoard()
    counts = defaultdict(Counter)
    terminal = None
    frames = game['frames']
    for i, after in enumerate(frames[1:]):
        side = board.turn
        color = SIDES[int(not side)]
        before = frames[i]
        sight = before[color]
        king = board.king(side)
        attackers = board.attackers(not side, king)
        kind = 'safeBeforeMove'
        if attackers:
            if any(sight[s] not in '?-' for s in attackers):
                kind = 'visibleAttack'
            elif i and sight == frames[i-1][color]:
                kind = 'hiddenAttackWithUnchangedView'
            else:
                kind = 'hiddenAttackWithChangedView'
        counts[color][kind] += 1
        move = board.parse_uci(after['move'])
        piece = board.piece_type_at(move.from_square)
        board.push(move)
        if board.king(side) is None or not board.is_attacked_by(not side, board.king(side)):
            continue
        assert after is frames[-1] and game['reason'] == 'King capturable'
        final_attackers = list(board.attackers(not side, board.king(side)))
        counts[color][kind + 'Lost'] += 1
        board.pop()
        escapes = []
        for alternative in referee.fow_moves(board):
            board.push(alternative)
            if not board.is_attacked_by(not side, board.king(side)):
                escapes.append(alternative.uci())
            board.pop()
        terminal = dict(ply=after['ply'], loser=color, before=kind, action=after['move'],
                        movedKing=piece == referee.chess.KING, truthSafeMoves=escapes,
                        previousMove=before['move'], bank=before['clocks'][int(not side)],
                        attackers=[dict(square=referee.chess.square_name(s), visible=sight[s] not in '?-') for s in final_attackers])
    return counts, terminal


def check_game(path, plan, lanes):
    spec = read(path / 'spec.json')
    score = read(path / 'score.json')
    assert all(score[k] == v for k, v in spec.items())
    seat = SIDES.index(spec['color'])
    receipt = read(path / 'receipt.json')
    assert receipt['roles'][seat] == 'candidate' and receipt['roles'][1-seat] == spec['opponent']
    assert receipt['clock'] == [180, 2]
    placement = read(path / 'worker/command.json')
    assert tuple(placement['cpuLane']) in lanes
    execution = read(path / 'worker/execution.json')
    assert execution['returncode'] == 0
    game = json.load(gzip.open(path / 'replay.json.gz'))
    assert game['id'] == path.name and game['timeControl'] == dict(baseSeconds=180, incrementSeconds=2)
    audit_frames(game, 12 if spec['stage'] == 'safety' else 10000)
    assert [game[c] for c in SIDES] == receipt['roles']
    pts = .5 if game['result'] == '1/2-1/2' else float((game['result'] == '1-0') == (seat == 0))
    assert (pts, game['result'], game['reason'], game.get('failedSide')) == (score['points'], score['result'], score['reason'], score['failed'])
    startups = [json.loads(row) for row in (path / 'startup.jsonl').read_text().splitlines()]
    events = json.load(gzip.open(path / 'isolation.json.gz'))
    traces = {}
    for i, (color, cmd) in enumerate(zip(SIDES, receipt['commands'])):
        assert int(cmd[cmd.index('--seed')+1]) == spec['seed'] + int(i != seat)*1000000
        assert cmd[cmd.index('--engine')+1].endswith('/' + plan['stockfish'])
        assert ('FOGITOS_PAIRED_REPLIES=1' in cmd) == (i == seat)
        binary = plan['output']+'/brain' if i == seat else plan['reserveBrain' if spec['opponent']=='reserve' else 'original']
        assert any(a.endswith('/'+binary) for a in cmd)
        assert [s['event'] for s in startups if s['label']==color] == ['queued','acquired','released']
        operations = {e['operation'] for e in events if e['side']==color}
        assert operations == {'freeze', 'resume'}
        with gzip.open(path / (color + '.jsonl.gz'), 'rt') as f:
            trace = list(map(json.loads, f))
        moves = [r['move'] for r in game['frames'][1+i::2]]
        n = min(len(trace), len(moves))
        assert len(moves)-1 <= len(trace) <= len(moves)+int(game.get('failedSide')==color)
        assert [r['move'] for r in trace[:n]] == moves[:n]
        if len(trace) < len(moves):
            assert game.get('failedSide') != color and len(game['frames'])-1-(1+2*(len(moves)-1)+i) in (0,1)
        traces[color] = trace[:n]
        for r in trace:
            assert ('partnerAttempts' in r) == (i == seat and r.get('decisionSource') == 'search')
    focus = traces[spec['color']]
    search = [r for r in focus if 'partnerAttempts' in r]
    for r in search:
        assert 0 <= r['partnerExpanded'] <= r['partnerSelected'] <= r['partnerLookups'] <= r['partnerAttempts']//4
        assert r['partnerExpanded'] <= r['expansions'] and r['partnerSeconds'] >= 0
    counts, terminal = classify_attacks(game)
    if terminal:
        color = terminal['loser']
        idx = (terminal['ply']-1)//2
        row = traces[color][idx] if idx < len(traces[color]) else {}
        terminal.update(game=path.name,candidateLost=color==spec['color'],
                        source=row.get('decisionSource'),worlds=row.get('positions'),
                        worldsSearched=row.get('rootWorlds'),pairedExpansions=row.get('partnerExpanded'))
    row = dict(seed=spec['seed'], color=spec['color'], points=pts, failedSide=score['failed'], ok=True, game=path.name,
               reason=score['reason'], count=len(focus), sources=Counter(r['decisionSource'] for r in focus),
               appliedTurns=sum(r['partnerExpanded']>0 for r in search), pairedExpansions=sum(r['partnerExpanded'] for r in search),
               totalExpansions=sum(r['expansions'] for r in search), seconds=execution['elapsedSeconds'],
               peakGiB=execution['peakProcessTreeRssBytes']/2**30, terminal=terminal,
               attacks={'candidate':counts[spec['color']], 'opponent':counts[SIDES[1-seat]]})
    assert row['appliedTurns'] == score['reached'] and row['pairedExpansions'] == score['expansions']
    return row, [r['partnerSeconds']*1000 for r in search]


def audit(out, partial=False):
    p = read(out/'protocol.json')
    verify_sources(out,p)
    lanes = set(map(tuple,read(out/'allocation.json')['lanes']))
    assert len(lanes) <= p['resources']['maximumWorkers']
    recorded = list(map(json.loads,(out/'completed.jsonl').read_text().splitlines()))
    ids = {(r['stage'],r['id']) for r in recorded}
    assert len(ids) == len(recorded)
    report = {'partial':partial, 'binary':sha(out/'brain'), 'lanes':len(lanes)}
    for stage in ('safety','match'):
        panels = {}
        for op in ('frozen','reserve'):
            rows = []
            lookup = []
            for entry in recorded:
                if entry['stage'] != stage or entry['opponent'] != op: continue
                path = out/stage/entry['id']
                assert entry == read(path/'score.json')
                row, times = check_game(path,p,lanes)
                rows.append(row)
                lookup.extend(times)
            start = p['safetySeed'] if stage=='safety' else p['firstSeed']
            pairs = 1 if stage=='safety' else p['pairs']
            expected = {(s,c) for s in range(start,start+pairs) for c in SIDES}
            actual = {(r['seed'],r['color']) for r in rows}
            assert len(actual)==len(rows) and actual<=expected
            if not partial or stage=='safety': assert actual == expected
            results = stats(rows)
            if partial: results.pop('paired95',None)
            sources = Counter()
            pressures = {s:Counter() for s in ('candidate','opponent')}
            for row in rows:
                sources.update(row['sources'])
                for k in pressures: pressures[k].update(row['attacks'][k])
            panels[op] = dict(**results,wdl=[sum(r['points']==x for r in rows) for x in (1,.5,0)],sources=sources,
                appliedGames=sum(r['appliedTurns']>0 for r in rows), appliedTurns=sum(r['appliedTurns'] for r in rows),
                pairedExpansions=sum(r['pairedExpansions'] for r in rows), totalExpansions=sum(r['totalExpansions'] for r in rows),
                lookupMs=timing(lookup), pressure=pressures, failures=[r['game'] for r in rows if r['failedSide']],
                ownForfeits=sum(r['failedSide']==r['color'] for r in rows),
                onBoardGames=sum(not r['failedSide'] for r in rows),onBoardPoints=sum(r['points'] for r in rows if not r['failedSide']),
                games=rows)
        report[stage] = panels
    if not partial:
        native = read(out/'summary.json')
        for op,panel in report['match'].items():
            for k in ('points','wdl','appliedGames','paired95','onBoardPoints','onBoardGames','ownForfeits'):
                assert panel[k]==native[op][k],(op,k)
        v5,parent=report['match']['frozen'],report['match']['reserve']
        report['advance']=(v5['points']>=30 and parent['points']>=28 and parent['paired95'][0]>.5
                           and all(x['ownForfeits']==0 and x['appliedGames']>=25 and x['onBoardPoints']>x['onBoardGames']/2
                                   for x in (v5,parent)))
        assert report['advance']==native['advance']
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--partial',action='store_true')
    args=parser.parse_args()
    report=audit(args.archive,args.partial)
    with args.output.open('x') as f:
        json.dump(report,f,indent=2)
        f.write('\n')
    for op,r in report['match'].items():
        print(op,r['points'],r['closed'],r['wdl'],r['failures'],r['appliedGames'])
