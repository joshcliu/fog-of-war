#!/usr/bin/env python3
"""Write the robustness plans for a v12 release candidate (goal criterion 4, V12_GOAL.md).

  python make_v12_robust.py RC FIRST_SEED "WHITE LINE IN WORDS" "BLACK LINE IN WORDS"
      e.g.  v12-rc9 2878000001 "qg: 2.Qd3 3.Bd2 4.c4 5.Qe3 6.cxd5" "eb"

RC is the packaged candidate on the host (release/RC). Five plans are written next to this file, one per test
opponent, each on its own seed block (FIRST_SEED + 2,000,000 * k; opponent seeds + 1,000,000):

  plan_RC_against_rc3.json    release/v12-rc3: lines q and a3 as White, e as Black, no defence. Arm RC, 100 games.
  plan_RC_against_gap.json    release/v12-gap: ...d5 ...c6 ...Qa5. Arm RC, 60 games.
  plan_RC_against_gap2.json   release/v12-gap2: the queen to a5 at move two. Arm RC, 60 games.
  plan_RC_against_gap3.json   release/v12-gap3: 2.Bg5, 2.c3 3.Qa4; ...Ng4, ...Ne4, ...Bb4, ...Nxd5. Arms RC and
                              OLD (v12-rc8's lines, guard off), 60 games each.
  plan_RC_against_gap4.json   release/v12-gap4: ...Bh6, ...Bg5, ...Nf5, ...Bf5, ...Qd6-b4. Arms RC and OLD.

The reference arms of the first three were played before (runs/v12rc8-against-rc3, v12lines4-against-gap,
v12rc8-against-gap2) and are not repeated; gap3 and gap4 have not been played against anything, so there arm OLD
shows whether the opponent's orders bite at all.
"""
import json
import sys
from pathlib import Path

HOST = '/mnt/md0/jcliu/fow-arena-route'
OLD = {'FOW_LINE_WHITE': 'qd', 'FOW_LINE_BLACK': 'ea', 'FOW_LINE_GUARD': '0'}
OPPONENTS = (
    ('rc3', 'v12-rc3', 50, False,
     'release/v12-rc3 as packaged: submitted v11 with opening lines in every game (a3 or q as White, e as Black), no defence, no veto.',
     'v11\'s play lost at once in 46 and 42 games of 100 against it (runs/v12rc6-against-rc3, runs/v12rc8-against-rc3); v12-rc8 as packaged in 0 of 100.'),
    ('gap', 'v12-gap', 30, False,
     'release/v12-gap: no line as White; as Black ...d5, ...c6 and the queen to a5 at move three (g3) or after ...e6 at move four (g4), half each, whatever White does.',
     'v12-rc8\'s White line lost at once in 30 White games of 30 against it (runs/v12lines4-against-gap).'),
    ('gap2', 'v12-gap2', 30, False,
     'release/v12-gap2: no line as White; as Black 1...c6 2...Qa5 (g2) or 1...c5 2...Qa5 (h2), half each, whatever White does.',
     'v12-rc8 lost at once in 0 White games of 30 against it and v11\'s play in 1 of 30 (runs/v12rc8-against-gap2).'),
    ('gap3', 'v12-gap3', 30, True,
     'release/v12-gap3: as White 1.d4 2.Bg5 (t) or 1.d4 2.c3 3.Qa4 (u), half each; as Black after ...d5 one of ...Nf6-g4 (n3), ...Nf6-e4 (n4), ...e6 ...Bb4 (b3), '
     '...Nf6 ...e6 and the knight retaking on d5 (k), a quarter each; whatever the other side does, no veto.',
     'Not played against anything before: orders that hit a queen our scripted lines put on a square they cannot see.'),
    ('gap4', 'v12-gap4', 30, True,
     'release/v12-gap4: no line as White; as Black after ...d5 one of ...g6 ...Bh6 (h6), ...e6 ...Be7 ...Bg5 (g5), ...e6 ...Ne7 ...Nf5 (nf), ...Bf5 (f5), '
     '...Qd6 ...Qb4 (q4), a fifth each, whatever White does, no veto.',
     'Not played against anything before: bishops and a knight aimed at a queen on e3 or d3, and the check from b4 that needs no c-pawn move.'),
)


def main():
    rc, first, white, black = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    here = Path(__file__).parent
    for k, (tag, package, pairs, old, opponent, before) in enumerate(OPPONENTS):
        arms = {'RC': {'env': {}}}
        if old:
            arms['OLD'] = {'env': dict(OLD)}
        games = 2 * pairs * len(arms)
        plan = dict(
            registeredAt='2026-12-06', clock=[180, 2], python='/mnt/md0/jcliu/fog-of-war/.venv-attacker-v1/bin/python',
            resources='Lanes of two physical cores (four threads) shared by both bots on Sketch5, as in the arena.',
            scoring='Win 1, draw 0.5, loss 0 from the candidate\'s side. Failures during play, including time forfeits, count as losses for the failing side. '
                    'Start failures are replayed up to three attempts.',
            seeds='Pair p uses candidate seed firstSeed+p and opponent seed firstSeed+1000000+p in both colors and in every arm. Natural starts. Fresh seeds, used in no earlier study.',
            candidatePackage=f'{HOST}/release/{rc}',
            id=f'arena-route-{rc}-against-{tag}-2026-12-06-v1',
            question=f'Goal criterion 4: does {rc}, as packaged, keep its king (and its queen) in the first 16 plies against {package}?',
            rationale=f'The owner added robustness to the goal on 2026-12-06: against every test opponent that plays a known unseen-queen order the candidate, as packaged, '
                      f'loses its king within 16 plies in under 10% of the games in which the order is played. {rc} plays White line {white} and Black line {black} '
                      f'with FOW_LINE_GUARD=1. {before}',
            intervention=f'release/{rc}. Arm RC: as packaged.' + (' Arm OLD: FOW_LINE_WHITE=qd, FOW_LINE_BLACK=ea, FOW_LINE_GUARD=0, which is v12-rc8\'s play on the same package.' if old else ''),
            arms=arms, opponent=opponent, opponentPackage=f'{HOST}/release/{package}',
            pairsPerArm=pairs, firstSeed=first + 2_000_000 * k,
            stoppingRule=f'Play all {games} games' + ('; arms interleaved by pair' if old else '') + '. Stop for review on any worker failure or forfeit by the candidate.',
            reading='Per arm and colour: games lost at once (king capture within 16 plies) and won at once (analysis/lines_report.py), by the opponent\'s order where it has '
                    'several; analysis/early_queen.py (our queen gone after 16 plies without the opponent\'s); analysis/line_veto_report.py; analysis/defence_triggers.py; '
                    'points with a paired bootstrap interval, W-D-L, failures.',
            selection='Criterion 4 holds against this opponent if arm RC loses at once in under 10% of the games of each colour in which the opponent plays an order; it fails at 25% '
                      'or more; between the two the lost positions are replayed before anything is concluded. A queen lost early is reported and read game by game; it is not '
                      'part of the bar.' + (' Arm OLD is the reference: it shows whether these orders bite against v12-rc8\'s lines.' if old else ''),
            limits=f'{2 * pairs} games an arm, {pairs} a colour, against scripted orders played by our own worker, which does nothing clever after them. It shows whether these '
                   'orders take the king, not that no other order does.')
        (here / f'plan_{rc.replace("-", "")}_against_{tag}.json').write_text(json.dumps(plan, indent=1))
    print('written for', rc, 'from seed', first)


if __name__ == '__main__':
    main()
