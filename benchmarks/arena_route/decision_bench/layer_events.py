"""Which of our post-search layers acted in a study's games, and how those games ended.

  python layer_events.py RUN ARM [ARM ...]

Reads RUN/rows.jsonl and RUN/metrics/ARM-PAIR-COLOUR.candidate.jsonl. Per arm: games in which the
opening check replaced the searched move (kingOverride with kingOpening), the plain king check did
(kingOverride after the opening), and the no-repeat rule did (repeatAvoided), with W-D-L and score.
Descriptive only: the games a rule acts in are not a random sample of games.
"""
import json, sys, collections

def main():
    run, arms = sys.argv[1], sys.argv[2:]
    rows = {}
    for line in open(run + '/rows.jsonl'):
        r = json.loads(line)
        rows[(r['arm'], r['pair'], r['color'])] = r
    for arm in arms:
        cats = collections.OrderedDict((k, []) for k in ('all', 'opening check', 'king check later', 'no-repeat', 'none of them'))
        counts = collections.Counter()
        for (a, pair, color), r in rows.items():
            if a != arm:
                continue
            f = '%s/metrics/%s-%03d-%s.candidate.jsonl' % (run, arm, pair, color)
            o = k = n = 0
            try:
                for line in open(f):
                    try:
                        m = json.loads(line)
                    except Exception:
                        continue
                    m = m.get('metrics', m)
                    if m.get('kingOverride'):
                        if m.get('kingOpening'):
                            o += 1
                        else:
                            k += 1
                    if m.get('repeatAvoided'):
                        n += 1
            except FileNotFoundError:
                continue
            p = r['points'] if r['color'] == 'white' else r['points']
            cats['all'].append(p)
            counts['opening'] += o; counts['later'] += k; counts['repeat'] += n
            if o: cats['opening check'].append(p)
            if k: cats['king check later'].append(p)
            if n: cats['no-repeat'].append(p)
            if not (o or k or n): cats['none of them'].append(p)
        print('%s: replacements a game: opening check %.2f, king check later %.2f, no-repeat %.2f' % (
            arm, counts['opening'] / max(1, len(cats['all'])), counts['later'] / max(1, len(cats['all'])), counts['repeat'] / max(1, len(cats['all']))))
        for name, ps in cats.items():
            if not ps:
                print('   %-18s  0 games' % name); continue
            w = sum(1 for p in ps if p == 1.0); d = sum(1 for p in ps if p == 0.5); l = len(ps) - w - d
            print('   %-18s %4d games  %3d-%3d-%3d  %5.1f%%' % (name, len(ps), w, d, l, 100 * sum(ps) / len(ps)))

main()
