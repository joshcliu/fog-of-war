import collections, glob, json, os, sys
run, arm, ref = sys.argv[1], sys.argv[2], sys.argv[3]
pts = {}
plies = {}
for line in open(f'{run}/rows.jsonl'):
    r = json.loads(line)
    pts[(r['arm'], r['pair'], r['color'])] = r['points']
    plies[(r['arm'], r['pair'], r['color'])] = r['plies']
early = {}
first = collections.Counter()
for path in sorted(glob.glob(f'{run}/metrics/{arm}-*.candidate.jsonl')):
    name = os.path.basename(path).split('.')[0]
    _, pair, color = name.rsplit('-', 2)
    turn = 0; n6 = n12 = 0
    for line in open(path):
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if 'choice' not in m:
            continue
        turn += 1
        if m.get('deepOverride'):
            if turn <= 6:
                n6 += 1; first[(color, turn, m.get('deepSearchedMove'), m['choice'])] += 1
            if turn <= 12:
                n12 += 1
    early[(int(pair), color)] = (n6, n12)
def table(label, keyf, order):
    groups = collections.defaultdict(list)
    for (pair, color), v in early.items():
        a, b = pts.get((arm, pair, color)), pts.get((ref, pair, color))
        if a is None or b is None:
            continue
        groups[keyf(v, color)].append((a, b))
    print(label)
    for g in order:
        if groups[g]:
            x = groups[g]
            print(f"   {g:22s} games {len(x):3d}   {arm} {100 * sum(a for a, _ in x) / len(x):5.1f}%   {ref} same seeds {100 * sum(b for _, b in x) / len(x):5.1f}%   difference {100 * sum(a - b for a, b in x) / len(x):+6.1f}")
table('by moves replaced in own turns 1-12', lambda v, c: '0' if v[1] == 0 else '1' if v[1] == 1 else '2' if v[1] == 2 else '3+', ['0', '1', '2', '3+'])
table('by moves replaced in own turns 1-6', lambda v, c: '0' if v[0] == 0 else '1' if v[0] == 1 else '2+', ['0', '1', '2+'])
table('by colour', lambda v, c: c, ['white', 'black'])
table('by colour and turns 1-6', lambda v, c: f"{c} {'none' if v[0] == 0 else 'some'}", ['white none', 'white some', 'black none', 'black some'])
print('most frequent replacements in turns 1-6 (colour, turn, search move > played):')
for (color, turn, a, b), n in first.most_common(14):
    print(f'   {color:5s} turn {turn}  {a} > {b}  x{n}')
