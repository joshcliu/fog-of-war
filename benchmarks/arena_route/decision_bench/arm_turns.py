import collections, glob, json, os, sys, statistics
run = sys.argv[1]
bands = [(1, 3), (4, 6), (7, 12), (13, 20), (21, 30), (31, 45), (46, 999)]
keys = ['searchSeconds', 'expansions', 'iterations', 'rootWorlds', 'carriedWorlds', 'freshWorlds', 'kingValueSearched', 'positions', 'stockfishCalls', 'replySeconds']
for arm in sys.argv[2:]:
    acc = {b: collections.defaultdict(list) for b in bands}
    after = collections.defaultdict(list)
    for path in sorted(glob.glob(f'{run}/metrics/{arm}-*.candidate.jsonl')):
        turn = 0; prev_replaced = None
        for line in open(path):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            if 'choice' not in m:
                continue
            turn += 1
            b = next(x for x in bands if x[0] <= turn <= x[1])
            for k in keys:
                v = m.get(k)
                if isinstance(v, (int, float)):
                    acc[b][k].append(v)
            acc[b]['small'].append(1. if (m.get('positions') or 0) <= 256 else 0.)
            if prev_replaced is not None and turn > 12:
                for k in ('carriedWorlds', 'rootWorlds', 'expansions', 'iterations'):
                    if isinstance(m.get(k), (int, float)):
                        after[(prev_replaced, k)].append(m[k])
            prev_replaced = bool(m.get('deepOverride'))
    print(f'{run} arm {arm}: per own turn, mean (median for belief size)')
    print('   turns     n    search s  expansions  iterations  roots  carried  fresh  value of move  belief median  small')
    for b in bands:
        a = acc[b]
        if not a['expansions']:
            continue
        mean = lambda k: sum(a[k]) / len(a[k]) if a[k] else float('nan')
        print(f"   {b[0]:3d}-{b[1]:<4d} {len(a['expansions']):5d}   {mean('searchSeconds'):6.2f}   {mean('expansions'):9.0f}   {mean('iterations'):8.0f}   {mean('rootWorlds'):5.0f}   {mean('carriedWorlds'):6.0f}  {mean('freshWorlds'):5.0f}   {mean('kingValueSearched'):+8.3f}      {statistics.median(a['positions']) if a['positions'] else float('nan'):9.0f}    {100 * mean('small'):4.1f}%")
    if after:
        for flag in (False, True):
            if after[(flag, 'carriedWorlds')]:
                print(f"   turn after a {'replaced' if flag else 'kept'} move (from turn 13): n {len(after[(flag, 'carriedWorlds')])}, carried {sum(after[(flag, 'carriedWorlds')]) / len(after[(flag, 'carriedWorlds')]):.0f}, roots {sum(after[(flag, 'rootWorlds')]) / len(after[(flag, 'rootWorlds')]):.0f}, expansions {sum(after[(flag, 'expansions')]) / len(after[(flag, 'expansions')]):.0f}, iterations {sum(after[(flag, 'iterations')]) / len(after[(flag, 'iterations')]):.0f}")
