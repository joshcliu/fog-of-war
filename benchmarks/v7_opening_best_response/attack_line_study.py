"""Search for short wins against release-source v7, then play independent full games."""
from concurrent.futures import ThreadPoolExecutor
import inspect
import json
import os
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v7_opening_best_response import attack_lines, build_player, verify_player
from benchmarks.v7_opening_best_response.attack_lines import FrozenLine, combinations, discover
from benchmarks.v7_opening_best_response.review import verify_game
from benchmarks.v7_opening_best_response.study import compete, evaluate


ID = 'local-v7-short-attack-best-response-2026-11-27-v1'
PLANS = ROOT / 'benchmarks/plans'
PLAN = PLANS / (ID + '.json')
COLORS = ('white', 'black')


def register():
    parent = PLANS / 'local-v7-white-hidden-knight-continuations-2026-11-27-v1.json'
    previous = json.loads(parent.read_bytes())
    p = {key: previous[key] for key in ('reader', 'brain', 'engine', 'model')}
    p.update(id=ID, output='results/' + ID, depth=8, proposals=36, proposalPerOpener=6,
             width=12, perOpener=3, perStream=4, maxTables=4, selectSeeds=12, testSeeds=24,
             selectionStart=3414000001, testStart=3417000001, orderSeed=752572, bootstrapSeed=752573,
             discovery=[dict(seat=s, first=m, seed=3412000001 + i * 2048) for i, (s, m) in
                        enumerate(((0, None), (0, None), (1, 'e2e4'), (1, 'd2d4'), (1, 'c2c4')))],
             hypothesis='A short attacking sequence can induce a recurring v7 defense that loses its king. A table indexed by the attacker’s exact private observation and actual move history can reuse such a sequence prospectively.',
             discoveryDesign='Simulate from the ordinary initial board. Black discovery covers three White first moves. Only the offline line generator sees the simulated board. The defender replays only its own complete observation and move history, at four rounds and a synthetic 180s bank. Rank legal attacker branches by pressure around the king and material; keep diverse opening moves. Admit only referee-confirmed King capturable wins by the eighth attacking move. Merge discovered choices only if all shared private keys agree. Unknown histories use ordinary v7.',
             selection='For each eligible seat, compare up to four frozen tables plus ordinary play on 12 fresh natural-start game seeds. Both sides freely choose actual moves. No prescribed opponent choices. Require at least 2 extra terminal points and at least 2 new early wins with a recorded policy change on seeds where ordinary play did not win early. An early win ends with King capturable by ply 16 as White or 17 as Black. Rank qualified tables by points, new early wins, then stable index. Use ordinary v7 for an unqualified seat. Stop if neither seat qualifies.',
             evaluation='Freeze the two-color policy and its SHA before a 24-seed natural-start assessment. In each block, each seat plays both the specialist and native control against ordinary release-source v7 with matched role seeds. Require >=60% candidate points, positive lower bound of a 95% paired seed-block bootstrap against control and >=8 changed candidate games. Report W/D/L per color. These are Mac four-round development games with elapsed time charged at 180+2. Fully timed Linux and independent fresh openings are necessary for the 85% goal.',
             resources='Two local lanes under the shared compute lock. No retries. Stop for worker errors, forfeits, hash or private replay mismatches. Preserve partial records.')
    here = Path(__file__).resolve().parent
    files = {parent, Path(__file__).resolve(), *[here / name for name in (
        'attack_lines.py', 'study.py', 'policy.py', 'review.py', 'build_player.py', 'verify_player.py')],
        ROOT / 'dist/fogitos-v7-tactical32.zip', ROOT / 'results/local-v7-same-seed-private-history-reproducibility-2026-11-27.json',
        ROOT / 'benchmarks/v7_alias_attack/local_check.py', ROOT / 'benchmarks/overflow_fork/family.py',
        ROOT / 'benchmarks/greek_gift_model/expert_choice_study.py',
        *[ROOT / f for f in previous['pins'] if f.startswith(('benchmarks/v6_live_forks/',
          'benchmarks/v5_deadline_reserve/', 'vendor/mit-starter/'))],
        *[ROOT / p[k] for k in ('reader', 'brain', 'engine')], *(ROOT / p['model']).glob('*.npz')}
    p['pins'] = {str(f.relative_to(ROOT)): digest(f) for f in sorted(files)}
    write(PLAN, p)


def export_player(destination):
    # The released protocol wrapper already supports private tables and feedback
    # of the played move. Embed the exact same unrestricted table reader as here.
    with TemporaryDirectory() as temp:
        template = Path(temp) / 'player.py'
        build_player.build(template)
        source = template.read_text()
    source = replace(source, Path(build_player.__file__).with_name('policy.py').read_text(),
                     'import hashlib\n' + inspect.getsource(FrozenLine))
    source = replace(source, 'OpeningPolicy(color,{},json.load(f)[color])',
                     'FrozenLine(color,json.load(f)[color])')
    compile(source, str(destination), 'exec')
    with destination.open('x') as output:
        output.write(source)


def stage(p, folder, pool, policies, count, start):
    folder.mkdir()
    records = []
    for block in range(count):
        tasks = [(side, arm, table) for side, variants in policies.items() for arm, table in variants.items()]
        random.Random(p['orderSeed'] + start + block).shuffle(tasks)
        def play(task):
            side, arm, table = task
            seat = COLORS[side]
            seed = start + 2048 * block
            out = folder / f'{block}-{arm}-{seat}'
            row = compete(p, side, seed, FrozenLine(seat, table), out)
            verify_game(out, FrozenLine(seat, table), side, seed)
            early = (row['points'] == 1 and row['result']['reason'] == 'King capturable'
                     and row['plies'] <= 2 * p['depth'] + side)
            return dict(block=block, side=side, arm=arm, seed=seed, points=row['points'],
                        plies=row['plies'], changed=row['changed'], early=early)
        records.extend(pool.map(play, tasks))
        print(folder.name, block + 1, 'of', count, flush=True)
    write(folder / 'closed.json', records)
    return records


def run(p):
    assert all(digest(ROOT / f) == h for f, h in p['pins'].items())
    out = ROOT / p['output']
    out.mkdir(exist_ok=False)
    os.environ.update(scorer_env(ROOT, sys.executable), FOW_PRIOR_MODEL=str(ROOT / p['model']),
                      FOGITOS_TARGET_ACTOR='1', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    export_player(out / 'player.py')
    verify_player.verify(p, out / 'player.py', out / 'protocol-parity')
    with ThreadPoolExecutor(max_workers=2) as pool:
        def search(spec):
            result = discover(p, spec['seat'], spec['first'], spec['seed'])
            write(out / f"discovery-{spec['seed']}.json", dict(spec=spec, **result))
            return result
        streams = list(pool.map(search, p['discovery']))
        tables = {}
        for side in (0, 1):
            options = combinations([r for r, spec in zip(streams, p['discovery'], strict=True)
                                    if spec['seat'] == side], p['maxTables'])
            if options:
                tables[side] = {'native': {}, **{str(i): opt['table'] for i, opt in enumerate(options)}}
            write(out / (COLORS[side] + '-options.json'), options)
        rows = stage(p, out / 'selection', pool, tables, p['selectSeeds'], p['selectionStart']) if tables else []
        frozen = {s: {} for s in COLORS}
        scores = {}
        for side, variants in tables.items():
            by_arm = {a: {r['block']: r for r in rows if r['side'] == side and r['arm'] == a} for a in variants}
            native = by_arm['native']
            base_points = sum(r['points'] for r in native.values())
            eligible = []
            for arm, group in by_arm.items():
                points = sum(r['points'] for r in group.values())
                new_wins = sum(r['early'] and bool(r['changed']) and not native[b]['early'] for b, r in group.items())
                scores[COLORS[side] + '-' + arm] = dict(points=points, newEarlyWins=new_wins)
                if arm != 'native' and points >= base_points + 2 and new_wins >= 2:
                    eligible.append((-points, -new_wins, int(arm)))
            if eligible:
                frozen[COLORS[side]] = variants[str(min(eligible)[2])]
        write(out / 'policy.json', frozen)
        checksum = digest(out / 'policy.json')
        write(out / 'frozen.json', dict(sha256=checksum, selection=scores,
              keys={side: len(table) for side, table in frozen.items()}))
        if not any(frozen.values()):
            write(out / 'result.json', dict(status='no qualifying attack table', selection=scores,
                  selectionGames=len(rows), holdoutGames=0, sha256=checksum))
            return
        arms = {s: {'native': {}, 'candidate': frozen[COLORS[s]]} for s in (0, 1)}
        held = stage(p, out / 'test', pool, arms, p['testSeeds'], p['testStart'])
        assert checksum == digest(out / 'policy.json')
        breakdown = {f'{color}-{arm}': [sum(r['points'] == value for r in held
                     if r['side'] == s and r['arm'] == arm) for value in (1, .5, 0)]
                     for s, color in enumerate(COLORS) for arm in ('native', 'candidate')}
        write(out / 'result.json', dict(assessment=evaluate(held, p), wdlByColor=breakdown,
              selectionGames=len(rows), holdoutGames=len(held), sha256=checksum))


if __name__ == '__main__':
    if sys.argv[1:] == ['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
