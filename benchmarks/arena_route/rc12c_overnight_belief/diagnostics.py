"""Apply postgame material labels only after both players have finished."""
from collections import Counter
import json
from archived_recaptures import material, square


def summarize_game(game, color, metrics):
    hidden = 0
    frames = game['frames']
    for i in range(int(color=='black'),len(frames)-3,2):
        before, ours, reply, next_ours = frames[i:i+4]
        target = square(ours['move'][2:4])
        victim = before['board'][target]
        if victim.lower() not in 'pnbrq' or victim.isupper()==(color=='white'):
            continue
        if square(reply['move'][2:4]) != target or before[color][square(reply['move'][:2])] != '?':
            continue
        hidden += int(material(before['board'],color)-material(next_ours['board'],color)>=2)
    totals = Counter()
    for line in metrics.read_text().splitlines():
        info = json.loads(line)
        if info.get('decisionSource') != 'search':
            continue
        totals['searchedTurns'] += 1
        for key in ('freshWorlds','carriedWorlds','rootWorlds','engineBoards','beliefEffective'):
            if isinstance(info.get(key),(int,float)):
                totals[key] += info[key]
                totals[key+'Turns'] += 1
    return dict(hiddenRecaptures=hidden, gameWithHiddenRecapture=int(hidden>0),**totals)

