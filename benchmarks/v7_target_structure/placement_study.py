"""Test whether v7's frozen placement prior discounts observation-equivalent threats."""
from collections import Counter
import ast
import gzip
import hashlib
import json
from pathlib import Path
import random
from statistics import mean
import subprocess
import sys
import tempfile
import time
from zipfile import ZipFile

from benchmarks.compute_slot import compute_slot
from benchmarks.v6_simulated_belief.data import Sightings
from benchmarks.v7_target_structure import hidden_attack_roots as roots, placement_odds as odds
from benchmarks.v7_target_structure import sampler_activity, twin_histories
from benchmarks.v7_target_structure.private_king_attack_study import HINDSIGHT
from benchmarks.v7_alias_attack.local_check import ROOT, digest, referee, write


ID = 'local-v7-opposing-placement-odds-2026-11-27-v1'
PLAN = ROOT / 'benchmarks/plans' / (ID + '.json')
OUT = ROOT / 'results' / ID
MODEL = ROOT / 'results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/model'
RELEASE = ROOT / 'dist/fogitos-v7-tactical32.zip'


def register():
    old = json.loads(HINDSIGHT.read_bytes())
    archive = json.loads(twin_histories.OUTPUT.read_bytes())
    cases, families = [], set()
    for game in old['games']:
        folder = ROOT / 'results' / old['source'] / 'match' / game['id']
        spec = json.loads((folder/'spec.json').read_bytes())
        assert digest(folder/'replay.json.gz') == game['sha256']
        cases.append((folder, game['seat'], 'mechanism'))
        families.add(tuple(spec['opening'][:4]))
    choices = []
    for rel in archive['pins']:
        if not rel.endswith('spec.json'):
            continue
        path = ROOT / rel
        s = json.loads(path.read_bytes())
        if len(s['opening']) >= 4 and s['color'] == 'white':
            choices.append((hashlib.sha256(('placement-transfer/'+rel).encode()).digest(),
                            tuple(s['opening'][:4]), path.parent))
    for _, family, folder in sorted(choices):
        if family in families:
            continue
        seat = ('white','black')[len(cases)%2]
        for f in ('spec.json','replay.json.gz',('black' if seat=='white' else 'white')+'.jsonl.gz'):
            path = folder/f
            assert digest(path) == archive['pins'][str(path.relative_to(ROOT))]
        cases.append((folder, seat, 'transfer'))
        families.add(family)
        if len(cases)==64:
            break
    assert len(cases)==64 and len(old['games'])==24
    files = [Path(__file__).resolve(), Path(odds.__file__), Path(sampler_activity.__file__),
             twin_histories.OUTPUT, HINDSIGHT, RELEASE, Path(referee.__file__)]
    with ZipFile(RELEASE) as z:
        for name in ('model/0.npz','model/1.npz','benchmarks/v6_simulated_belief/data.py',
                     'benchmarks/v6_tactical_sampler/cpu_model.py','benchmarks/v6_tactical_sampler/server.py'):
            path = MODEL / Path(name).name if name.startswith('model/') else ROOT/name
            if name.endswith('/data.py'):
                # Packaging retains the exact inference declarations and omits the training exporter.
                local = [ast.dump(n) for n in ast.parse(path.read_bytes()).body]
                assert all(ast.dump(n) in local for n in ast.parse(z.read(name)).body)
            else:
                assert z.read(name) == path.read_bytes()
            files.append(path)
    for folder, seat, _ in cases:
        files.extend(folder / name for name in ('spec.json','replay.json.gz',
            ('black' if seat=='white' else 'white')+'.jsonl.gz'))
    write(PLAN,dict(id=ID, cases=[dict(folder=str(f.relative_to(ROOT)),seat=s,group=g) for f,s,g in cases],
        pins={str(f.relative_to(ROOT)):digest(f) for f in files}, bootstrap=3636150001,
        design='24 existing mechanism games and 40 disjoint four-ply opening families selected by input hash, 20 attacking seats per color in transfer. After the prescribed opening, score every attacker move sharing the actual move\'s complete next defender sight and legal menu on the audited origin. Exclude terminal substitutions. Before joining the next reply, seal the frozen network logits for the attacker layouts. Reproduce the server arithmetic in both colors. Given the same recorded reply, identify alternative moves that newly allow immediate king capture. Within each such position compare all winning alternatives to all nonwinning siblings, assigning half credit to equal scores; weight origins equally within game and games equally. Count whether the target actually used its placement scorer at the original reply. No new matches or classifier fitting. Opponent views and referee boards in this audit are an oracle diagnostic.',
        gate='Require at least eight transfer games with a newly winning sibling, four different transfer games with an eligible scorer-active opportunity, and mean within-game probability that winning siblings score lower than nonwinning siblings above .60 with an opening-bootstrap 95% lower bound above .50. A pass earns a private-history intervention. A miss ends direct placement surprise as a standalone move selector. The score is unnormalized and distinct from carried group prior. No claim about new game points.'))


def grouped_views(board, counts, real, view):
    """Generate siblings before reading which defender action follows the real move."""
    board.push(real)
    defender = board.turn
    menu = sorted(m.uci() for m in referee.fow_moves(board))
    board.pop()
    siblings = {}
    for move in referee.fow_moves(board):
        board.push(move)
        try:
            if referee.observation(board, defender) != view:
                continue
            key = referee.position_key(board)
            counts[key] += 1
            try:
                if referee.outcome(board, counts) or sorted(m.uci() for m in referee.fow_moves(board)) != menu:
                    continue
            finally:
                counts[key] -= 1
                if not counts[key]:
                    del counts[key]
            siblings[move.uci()] = referee.observation(board, not defender)
        finally:
            board.pop()
    return siblings


def check_wire(model):
    result = {}
    with tempfile.TemporaryDirectory() as tmp, ZipFile(RELEASE) as release:
        dest = Path(tmp)
        server = 'benchmarks/v6_tactical_sampler/server.py'
        for name in (server, 'benchmarks/v6_simulated_belief/data.py','benchmarks/v6_tactical_sampler/cpu_model.py'):
            release.extract(name,dest)
        for defender in (True, False):
            board = referee.FowBoard()
            events = [referee.observation(board,defender)]
            memory = Sightings()
            memory.observe(events[0],0,defender)
            prefix = ['e2e4','d7d5','e4d5'] + (['d8d5'] if defender else [])
            for ply, action in enumerate(prefix,1):
                if board.turn==defender:
                    memory.own_move(action,defender)
                    events.append(action)
                board.push(board.parse_uci(action))
                view = referee.observation(board,defender)
                events.append(view)
                memory.observe(view,ply,defender)
            assert board.turn==defender
            siblings = [referee.observation(board,not defender)]
            layouts = [board.copy(stack=False)]
            # The unchanged view is only for these arithmetic comparisons.
            # Move one of our pieces between two squares hidden from the defender.
            hidden = [s for s,c in enumerate(view) if c=='?']
            for src in hidden:
                piece = board.piece_at(src)
                if piece is None or piece.color==defender:
                    continue
                target = next((s for s in hidden if not board.piece_at(s)),None)
                if target is None:
                    continue
                copy = board.copy(stack=False)
                copy.remove_piece_at(src)
                copy.set_piece_at(target,piece)
                layouts.append(copy)
                siblings.append(referee.observation(copy,not defender))
                break
            assert len(layouts)==2
            wire=[]
            for pos in layouts:
                layout=['0']*64
                for sq,piece in pos.piece_map().items():
                    if piece.color!=defender:
                        layout[sq if defender else sq^56]=str(piece.piece_type)
                wire.append(''.join(layout))
            request=' '.join(['0',str(time.monotonic()+60),str(len(events)),*events,*wire])
            side='w' if defender else 'b'
            proc=subprocess.run([sys.executable,'-I',str(dest/server),side,str(MODEL)],input=request+'\n',
                                cwd=dest,text=True,capture_output=True,check=True,timeout=60)
            ready, reply=proc.stdout.splitlines()
            assert ready=='ready' and int(reply.split()[0])==len(events)
            got=model.score(memory,ply,defender,siblings)
            expected=list(map(float,reply.split()[1:]))
            assert len(expected)==len(got)
            error=max(abs(e-g) for e,g in zip(expected,got,strict=True))
            assert error<1e-5
            result[side]=dict(placements=len(layouts),maxError=float(error))
    return result


def predict(case, model):
    folder = ROOT / case['folder']
    frames = roots.read_gzip(folder/'replay.json.gz')['frames']
    prefix = len(json.loads((folder/'spec.json').read_bytes())['opening'])
    defender = case['seat']=='black'
    side = 'white' if defender else 'black'
    memory = Sightings()
    memory.observe(frames[0][side], 0, defender)
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    rows = []
    for ply, after in enumerate(frames[1:], 1):
        move = board.parse_uci(after['move'])
        their_turn = board.turn == defender
        if their_turn:
            memory.own_move(after['move'], defender)
        memory.observe(after[side], ply, defender)
        if not their_turn and prefix < ply < len(frames)-1:
            options = grouped_views(board, counts, move, after[side])
            assert after['move'] in options
            if len(options)>1:
                actions = sorted(options)
                logits = model.score(memory, ply, defender, [options[a] for a in actions])
                rows.append(dict(ply=ply, played=after['move'], logits=dict(zip(actions,map(float,logits),strict=True))))
        board.push(move)
        counts[referee.position_key(board)] += 1
    return rows


def grade(case, sealed):
    folder = ROOT / case['folder']
    frames = roots.read_gzip(folder/'replay.json.gz')['frames']
    defender = 'black' if case['seat']=='white' else 'white'
    with gzip.open(folder/(defender+'.jsonl.gz'),'rt') as f:
        logs={r['decision']:r for r in map(json.loads,f)}
    board = referee.FowBoard()
    records = {r['ply']:r for r in sealed}
    hits = []
    for ply, frame in enumerate(frames[1:],1):
        if ply in records:
            r = records[ply]
            assert r['played']==frame['move']
            reply=frames[ply+1]['move']
            winning=set()
            for m in r['logits']:
                board.push(board.parse_uci(m))
                board.push(board.parse_uci(reply))
                if board.is_attacked_by(board.turn,board.king(not board.turn)):
                    winning.add(m)
                board.pop()
                board.pop()
            if winning and r['played'] not in winning:
                other = r['logits'].keys()-winning
                ranks = [float(r['logits'][w] < r['logits'][a])+.5*(r['logits'][w]==r['logits'][a])
                         for w in winning for a in other]
                log=logs.get(ply//2+1)
                assert log is None or log['move']==reply
                hits.append(dict(ply=ply, actualReply=reply, winning=sorted(winning), lower=mean(ranks),
                    siblings=len(r['logits']), sampler=sampler_activity.mode(log)))
        board.push(board.parse_uci(frame['move']))
    return dict(**case,ambiguous=len(sealed),hits=hits)


def summarize(rows, seed):
    informative=[r for r in rows if r['hits']]
    scores=[mean(h['lower'] for h in r['hits']) for r in informative]
    rng=random.Random(seed)
    boot=sorted(mean(rng.choices(scores,k=len(scores))) for _ in range(5000)) if scores else []
    return dict(games=len(rows), ambiguous=sum(r['ambiguous'] for r in rows), gamesWithHit=len(scores),
        hits=sum(len(r['hits']) for r in rows), gamesWithActiveHit=sum(any(h['sampler']=='scored' for h in r['hits']) for r in rows),
        lower=mean(scores) if scores else None, paired95=[boot[124],boot[4874]] if boot else None)


def run():
    p=json.loads(PLAN.read_bytes())
    assert all(digest(ROOT/k)==v for k,v in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    try:
        model=odds.PlacementOdds(MODEL)
        write(OUT/'wire-parity.json',check_wire(model))
        for i,case in enumerate(p['cases']):
            write(OUT/f'predictions-{i}.json',predict(case,model))
        fingerprints=[digest(OUT/f'predictions-{i}.json') for i in range(len(p['cases']))]
        write(OUT/'sealed.json',fingerprints)
        results=[]
        for i,case in enumerate(p['cases']):
            receipt=OUT/f'predictions-{i}.json'
            assert digest(receipt)==fingerprints[i]
            results.append(grade(case,json.loads(receipt.read_bytes())))
        write(OUT/'grades.json',results)
        old={g['id']:{h['ply']:sorted(h['winningAlternatives']) for h in g['hits']}
             for g in json.loads(HINDSIGHT.read_bytes())['games']}
        for row in results:
            if row['group']=='mechanism':
                assert {h['ply']:h['winning'] for h in row['hits']}==old[Path(row['folder']).name]
        summaries={group:summarize([r for r in results if r['group']==group],p['bootstrap']) for group in ('mechanism','transfer')}
        t=summaries['transfer']
        write(OUT/'result.json',dict(protocol=digest(PLAN),groups=summaries,
            qualifies=t['gamesWithHit']>=8 and t['gamesWithActiveHit']>=4 and t['lower']>.60 and t['paired95'][0]>.50))
    except BaseException as exc:
        write(OUT/'failure.json',dict(error=repr(exc)))
        raise


if __name__ == '__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run()
    else:
        raise SystemExit('Use register or no arguments')
