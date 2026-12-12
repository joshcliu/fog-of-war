#!/usr/bin/env python3
"""How often do arena bots leave their king capturable, and how often does our move model say they do?

  python unseen_check_rate.py PREFIX TABLE.bin [t0 t1 t2 t3]        (files of move_policy/extract.cpp, engine_values.cpp)

A legal move carries in slot K whether it leaves the mover's king capturable by a man the mover could see or
only by men it cannot see. Positions are grouped by the share of legal moves that do so only by unseen men:
a large share means the king is under an attack the mover cannot see (it must move the king, block or take to
survive); a small share means a few moves would walk into an unseen attack. Per group: positions, how often the
move played left the king capturable by unseen men, and that chance under the table alone and under the table
with the engine terms (default 2.816 -7.948 0.032 0.358, the shipped ones), both with a tenth spread evenly
as in the worker. Every seventh game only (the games held out from the table's fit) unless ALL=1.
"""
import os
import sys

import numpy as np

SLOTS = 11
K_SEEN, K_UNSEEN = 31586, 31587


def main():
    prefix, table_path = sys.argv[1], sys.argv[2]
    terms = [float(x) for x in sys.argv[3:7]] or [2.816, -7.948, 0.032, 0.358]
    pos = np.fromfile(prefix + '.pos', dtype=np.int32).reshape(-1, 4)
    cand = np.fromfile(prefix + '.cand', dtype=np.int32).reshape(-1, SLOTS + 1)
    value = np.fromfile(prefix + '.engine.f32', dtype=np.float32)
    table = np.fromfile(table_path, dtype=np.float32)
    assert len(table) == K_UNSEEN + 1, len(table)
    meta = [line.rstrip('\n').split('\t') for line in open(prefix + '.meta.tsv')]
    game = np.array([int(meta[i][0]) for i in pos[:, 0]])
    name = np.array([meta[i][2] for i in pos[:, 0]])
    count = pos[:, 1].astype(np.int64)
    n = len(pos)
    start = np.concatenate([[0], np.cumsum(count)[:-1]])
    segment = np.repeat(np.arange(n), count)
    played = start + pos[:, 2]
    unseen = cand[:, 10] == K_UNSEEN
    seen = cand[:, 10] == K_SEEN
    print(f'table weights for slot K: by a seen man {table[K_SEEN]:+.3f}, only by unseen men {table[K_UNSEEN]:+.3f}')
    score = table[cand[:, :SLOTS]].sum(1).astype(np.float64)
    best = np.full(n, -2.)
    np.maximum.at(best, segment, value)
    b = best[segment]
    engine = terms[0] * value + terms[1] * np.minimum(b - value, .3) + terms[2] * (value >= b - 1e-6) + terms[3] * (value >= b - .03)

    def chance(z, mask):
        top = np.full(n, -1e30)
        np.maximum.at(top, segment, z)
        e = np.exp(z - top[segment])
        total = np.bincount(segment, e, n)
        hit = np.bincount(segment, e * mask, n)
        return .9 * hit / total + .1 * np.bincount(segment, mask.astype(float), n) / count

    share = np.bincount(segment, unseen.astype(float), n) / count
    share_seen = np.bincount(segment, seen.astype(float), n) / count
    table_chance, both_chance = chance(score, unseen), chance(score + engine, unseen)
    keep = np.ones(n, bool) if os.environ.get('ALL') else game % 7 == 0
    did = unseen[played]
    print(f'{keep.sum()} positions; the move played left the king capturable only by unseen men in {did[keep].sum()} ({100 * did[keep].mean():.2f}%), by a seen man in {seen[played][keep].sum()}')
    print(f"{'share of legal moves that do':>30s}{'positions':>11s}{'played':>9s}{'table':>9s}{'with engine':>13s}{'even':>8s}")
    for low, high in ((0, 1e-9), (1e-9, .05), (.05, .15), (.15, .4), (.4, .7), (.7, .9), (.9, 1.01)):
        m = keep & (share >= low) & (share < high)
        if not m.any():
            continue
        print(f'{f"{low:.2f} to {high:.2f}":>30s}{m.sum():11d}{100 * did[m].mean():8.1f}%{100 * table_chance[m].mean():8.1f}%{100 * both_chance[m].mean():12.1f}%{100 * share[m].mean():7.1f}%')
    under = keep & (share >= .4)
    print(f'under an unseen attack (0.4 and more): {under.sum()} positions, king left capturable {100 * did[under].mean():.1f}%; by team (40 or more such positions):')
    for team in sorted(set(name[under]), key=lambda t: -(under & (name == t)).sum()):
        m = under & (name == team)
        if m.sum() >= 40:
            print(f'  {team[:28]:28s}{m.sum():6d}{100 * did[m].mean():8.1f}%   table {100 * table_chance[m].mean():5.1f}%   with engine {100 * both_chance[m].mean():5.1f}%')
    walk = keep & (share > 0) & (share < .4)
    print(f'a few moves would walk in (under 0.4): {walk.sum()} positions, walked in {100 * did[walk].mean():.2f}%; table {100 * table_chance[walk].mean():.2f}%, with engine {100 * both_chance[walk].mean():.2f}%, even {100 * share[walk].mean():.1f}%')
    m = keep & (share_seen >= .4)
    print(f'under a seen attack (0.4 and more of the moves leave the king to a seen man): {m.sum()} positions, left capturable {100 * (seen[played] | did)[m].mean():.2f}%')


if __name__ == '__main__':
    main()
