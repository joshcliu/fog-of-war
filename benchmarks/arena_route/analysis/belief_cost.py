"""Belief-update seconds per game for the candidate, by arm letter (default: fifth letter, the boards kept).

  python belief_cost.py RUN [LETTER_INDEX]
"""
import json, sys, glob, os, collections
run = sys.argv[1]; index = int(sys.argv[2]) if len(sys.argv) > 2 else 4
def q(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]
groups = collections.defaultdict(list); worst = collections.defaultdict(list); peak = collections.defaultdict(list); when = collections.defaultdict(list)
for path in glob.glob(f'{run}/metrics/*.candidate.jsonl'):
    arm = os.path.basename(path).split('-')[0]
    total = 0.; big = 0.; boards = 0; at = 0
    for line in open(path):
        try: m = json.loads(line)
        except Exception: continue
        s = m.get('beliefSeconds', 0.); total += s
        if s > big: big = s; at = m.get('seq', 0)
        boards = max(boards, m.get('positions', 0))
    key = arm[index].isupper()
    groups[key].append(total); worst[key].append(big); peak[key].append(boards); when[key].append(at)
for key in (False, True):
    v = groups[key]
    if not v: continue
    print(f"{'on ' if key else 'off'} games {len(v):4d}  belief seconds a game: median {q(v, .5):5.1f}  90% {q(v, .9):5.1f}  99% {q(v, .99):5.1f}  max {max(v):5.1f};  "
          f"largest single update: median {q(worst[key], .5):4.1f}  90% {q(worst[key], .9):5.1f}  max {max(worst[key]):5.1f} (own move number, median {q(when[key], .5)});  "
          f"most boards at a search: median {q(peak[key], .5)}  90% {q(peak[key], .9)}  max {max(peak[key])}")
