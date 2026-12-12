"""Games of our studies in which the candidate lost its belief: one line per decision to replay.

  python empty_list.py RUN[:LETTER_INDEX_THAT_MUST_BE_LOWER] ...   ->  lines "GAME_PATH TEAM PLY PREFIX"

For each such game: the candidate's first turn without a belief and its next turns (offsets 0, 1, 2, 4, 7).
"""
import json, sys, glob, os, gzip
for spec in sys.argv[1:]:
    run, _, index = spec.partition(':')
    for path in sorted(glob.glob(f'{run}/metrics/*.candidate.jsonl')):
        key = os.path.basename(path).replace('.candidate.jsonl', '')
        arm, pair, color = key.rsplit('-', 2)
        if index and arm[int(index)].isupper(): continue
        seqs = []
        for line in open(path):
            try: m = json.loads(line)
            except Exception: continue
            seqs.append((m.get('seq'), bool(m.get('empty'))))
        first = next((s for s, e in seqs if e), None)
        if first is None: continue
        last = max(s for s, e in seqs)
        game = f'{run}/games/{key}.json.gz'
        if not os.path.exists(game): continue
        for off in (0, 1, 2, 4, 7):
            s = first + off
            if s > last: break
            ply = 2 * (s - 1) + (0 if color == 'white' else 1)
            print(game, arm, ply, os.path.basename(run) + '.')
