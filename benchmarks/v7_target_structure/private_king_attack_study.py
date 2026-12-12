"""Seal private attack choices before looking up counterfactuals on the referee board."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, digest, referee, write
from benchmarks.v7_target_structure.private_king_attacks import AttackReader, load_rates


ID = 'local-v7-private-attack-recognition-2026-11-27-v1'
PLAN = ROOT / 'benchmarks/plans' / (ID + '.json')
RATES = ROOT / 'results/private-enemy-king-filter-v1/model.json'
HINDSIGHT = ROOT / 'results/local-v7-observation-equivalent-attacks-2026-11-27-v1/recorded-defenses.json'
TWINS = ROOT / 'results/local-v7-same-seed-private-history-reproducibility-2026-11-27.json'


def register():
    from benchmarks.v7_target_structure import private_king_attacks
    from benchmarks.private_danger import king_filter
    prior = json.loads(HINDSIGHT.read_bytes())
    twins = json.loads(TWINS.read_bytes())
    cases = []
    for g in prior['games']:
        path = ROOT / 'results' / prior['source'] / 'match' / g['id'] / 'replay.json.gz'
        assert digest(path) == g['sha256']
        pre = json.loads(path.with_name('spec.json').read_bytes())['opening']
        cases.append(dict(source=str(path.relative_to(ROOT)), seat=g['seat'], prefix=len(pre), group='previous'))
    for name in sorted({b['source'] for b in twins['blocks']}):
        blocks = sorted((b for b in twins['blocks'] if b['source'] == name and not b['prefix']), key=lambda b:b['seed'])
        assert len(blocks) == 50
        for i, b in enumerate(blocks[:20]):
            path = ROOT/'results'/name/'direct'/f"direct-v7-{b['seed']}-v7-white"/'replay.json.gz'
            assert digest(path) == twins['pins'][str(path.relative_to(ROOT))]
            cases.append(dict(source=str(path.relative_to(ROOT)), seat=('white','black')[i%2],
                              prefix=0, group='ungraded'))
    assert len(cases)==84 and len({c['source'] for c in cases})==84
    sources = [RATES, HINDSIGHT, TWINS, Path(private_king_attacks.__file__), Path(king_filter.__file__),
               Path(__file__).resolve(), ROOT/'vendor/mit-starter/uniform_random.py', ROOT/'vendor/mit-starter/referee.py']
    pins = {str(f.relative_to(ROOT)):digest(f) for f in sources}
    pins.update({case['source']:digest(ROOT/case['source']) for case in cases})
    write(PLAN,dict(id=ID, output='results/'+ID, cases=cases, pins=pins,
          question='Can the attacking player independently find hidden king threats that win against the reply v7 actually played?',
          policy='Use the 64-square private enemy-king filter with its frozen November 14 phase-specific stay, step and castle rates. Score every privately legal action by the mass of current king squares attacked immediately afterward, with unknown intermediate squares treated as blocked. Require +0.25 probability over the native move to switch. Break equal scores in favor of native, then by fixed view/move hash. Seal all predictions before grading. This rule makes no prediction of a king move or a newly opened enemy ray.',
          populations='Report prior 24 games and their 20 known opportunities separately. The prospective diagnostic uses the first 20 natural-start seeds per timed archive, one game per seed, alternating colors. Those games were previously used for ordinary reply analysis and have never been graded for this action rule. No fitting. The final scheduled decision without a recorded reply is ineligible.',
          assessment='Check the privately generated legal menu and support of the actual current king on every evaluated turn. Pay one-step credit only when the two choices give v7 the same private observation and legal menu and its recorded reply leaves the king capturable on the alternative. Report changed defender inputs separately. Count new immediate own-king exposures even when the view differs. Report at most one possible saving per game in the diagnostic. Advance to prospective full games only if at least four game points are potentially recoverable in distinct originally non-winning games on the 60 additional games, and clean immediate exposures across changed decisions do not outnumber newly winning aliases. Otherwise abandon this rule as a move selector. Referee-assisted scoring gives no strength result.',
          resources='Single low-priority Mac archive analysis. No engine, live game or network connection. All outputs exclusive-create, no rerolls.'))


def read_frames(path):
    with gzip.open(path, 'rt') as f:
        return json.load(f)


def propose(case, rates):
    frames = read_frames(ROOT/case['source'])['frames']
    seat = case['seat']
    white = seat == 'white'
    reader = AttackReader(white, rates)
    rows = {}
    for index, frame in enumerate(frames[:-1]):
        reader.observe(frame[seat])
        if (index % 2 == 0) != white:
            continue
        # The native action is available at decision time in the playing wrapper.
        own = frames[index+1]['move']
        if index >= case['prefix'] and index+2 < len(frames):
            rows[index+1] = reader.rank(own)
        reader.sight.record_move(referee.chess.Move.from_uci(own))
    return rows


def grade(case, rows, known):
    game = read_frames(ROOT/case['source'])
    frames = game['frames']
    side = case['seat']=='white'
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    records, old_hits = [], []
    for ply, frame in enumerate(frames[1:], 1):
        own = board.parse_uci(frame['move'])
        if ply in rows:
            row = rows[ply]
            assert board.turn == side and row['native'] == own.uci()
            menu = {m.uci() for m in referee.fow_moves(board)}
            assert set(row['ranked']) == menu
            current_king = board.king(not side)
            mass = row['kingMass'].get(current_king, 0.)
            assert mass>0, (case, ply, current_king, row['kingMass'])
            pick = row['pick']
            next_move = frames[ply+1]['move']
            choice = board.parse_uci(pick)
            board.push(own)
            defender_view = referee.observation(board, not side)
            legal_replies = {m.uci() for m in referee.fow_moves(board)}
            board.push(board.parse_uci(next_move))
            native_wins = board.is_attacked_by(side, board.king(not side))
            board.pop()
            board.pop()
            board.push(choice)
            position = referee.position_key(board)
            counts[position] += 1
            terminal = referee.outcome(board,counts)
            counts[position] -= 1
            exposed = terminal == (('0-1' if side else '1-0'), 'King capturable')
            alias = terminal is None and referee.observation(board,not side)==defender_view and {
                    m.uci() for m in referee.fow_moves(board)}==legal_replies
            win = False
            lost_win = False
            if alias:
                board.push(board.parse_uci(next_move))
                alt_wins = board.is_attacked_by(side, board.king(not side))
                win = alt_wins and not native_wins
                lost_win = native_wins and not alt_wins
                board.pop()
            board.pop()
            records.append(dict(ply=ply, changed=pick!=own.uci(), alias=alias, newWin=win,
                                newlyExposed=exposed, losesNativeImmediateWin=lost_win))
            if ply in known:
                moves = known[ply]['winningAlternatives']
                old_hits.append(dict(ply=ply, originally=own.uci(), pick=pick, wins=moves,
                             rank=min(row['ranked'].index(m)+1 for m in moves), selected=pick in moves,
                             gain=max(row['scores'][m] for m in moves)-row['scores'][own.uci()],
                             king=referee.chess.square_name(current_king), mass=mass, lastSeen=row['lastSeen'],
                             support=len(row['kingMass']), realKingVisible=frames[ply-1][case['seat']][current_king]!='?'))
        board.push(own)
        counts[referee.position_key(board)] += 1
    points = .5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==side)
    assert len(old_hits)==len(known)
    return dict(source=case['source'], seat=case['seat'], group=case['group'], points=points,
                turns=len(records), changed=[r for r in records if r['changed']], priorHits=old_hits)


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    out = ROOT/p['output']
    out.mkdir(exist_ok=False)
    rates = load_rates(RATES)
    proposals = out/'private'
    proposals.mkdir()
    hashes = []
    for i, case in enumerate(p['cases']):
        packet = proposals/f'{i}.json.gz'
        data = json.dumps(propose(case,rates), separators=(',',':')).encode()
        with gzip.open(packet,'xb') as handle:
            handle.write(data)
        hashes.append(digest(packet))
    write(out/'sealed.json',hashes)
    prior = {g['id']:{h['ply']:h for h in g['hits']} for g in json.loads(HINDSIGHT.read_bytes())['games']}
    groups = defaultdict(list)
    for i, case in enumerate(p['cases']):
        packet=proposals/f'{i}.json.gz'
        assert digest(packet)==hashes[i]
        with gzip.open(packet,'rt') as f:
            rows = {int(t):r for t,r in json.load(f).items()}
        for r in rows.values():
            r['kingMass']={int(k):v for k,v in r['kingMass'].items()}
        groups[case['group']].append(grade(case,rows,prior.get(Path(case['source']).parent.name,{})))
    summary = {}
    for name,games in groups.items():
        changes=[r for g in games for r in g['changed']]
        old=[r for g in games for r in g['priorHits']]
        possible=sum(1.-g['points'] for g in games if any(r['newWin'] for r in g['changed']))
        summary[name]=dict(games=len(games),turns=sum(g['turns'] for g in games),changes=len(changes),
              unchangedDefenderInput=sum(r['alias'] for r in changes),newKingWins=sum(r['newWin'] for r in changes),
              newlyExposed=sum(r['newlyExposed'] for r in changes),lostImmediateWins=sum(r['losesNativeImmediateWin'] for r in changes),
              possiblePoints=possible,previousOpportunities=len(old),previousCorrect=sum(r['selected'] for r in old),
              topThree=sum(r['rank']<=3 for r in old))
    s=summary['ungraded']
    write(out/'result.json', dict(summary=summary,groups=groups,
          qualifies=s['possiblePoints']>=4 and s['newlyExposed']<=s['newKingWins']))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
