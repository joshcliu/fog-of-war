"""Verify each closed terminal result and summarize the two playable arms."""
from collections import Counter
import gzip
import json
import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'results/sketch5-v7-reveal-and-sighting-300-2026-11-24-v1'


def read(path):
    return json.loads(path.read_bytes())


def clean_paired_result(pairs, bootstrap_seed):
    deltas=[]
    dropped=[]
    for seed in sorted({s for s,_ in pairs}):
        seats=[pairs.get((seed,c),{}) for c in ('white','black')]
        if any(set(arms)!={'score','filter'} for arms in seats):
            continue
        if any(r['forfeit'] for arms in seats for r in arms.values()):
            dropped.append(seed)
            continue
        deltas.append(sum(arms['score']['points']-arms['filter']['points'] for arms in seats)/2)
    if not deltas:
        return dict(openings=0,excluded=dropped)
    rng=random.Random(bootstrap_seed)
    boot=sorted(sum(rng.choices(deltas,k=len(deltas)))/len(deltas) for _ in range(20000))
    return dict(openings=len(deltas),excluded=dropped,delta=sum(deltas)/len(deltas),interval=[boot[499],boot[19499]])


def same_position_filter_timing(folder, fixtures):
    """Compare the same seat's private inputs against the color-swapped game until first divergence."""
    cells={}
    for (seed,seat),arms in fixtures.items():
        if 'filter' in arms and not arms['filter']['forfeit']:
            cells.setdefault(seed,{})[seat]=arms['filter']
    report=Counter()
    for seats in cells.values():
        if set(seats)!={'white','black'}:
            continue
        report['colorSwappedPairs']+=1
        games={}
        for seat,row in seats.items():
            with gzip.open(folder/'match'/row['id']/'replay.json.gz','rt') as f:
                games[seat]=json.load(f)['frames']
        limit=min(map(len,games.values()))-1
        for i,(a,b) in enumerate(zip(games['white'],games['black'])):
            if a['move']!=b['move']:
                limit=i
                break
        for seat in ('white','black'):
            raw=[]
            for mode in (seat, 'white' if seat=='black' else 'black'):
                with gzip.open(folder/'match'/seats[mode]['id']/(seat+'.jsonl.gz'),'rt') as f:
                    raw.append(list(map(json.loads,f)))
            for turn,(a,b) in enumerate(zip(*raw)):
                ply=2*turn+int(seat=='black')
                if ply>=limit:break
                if ply<len(seats[seat]['opening']):continue
                if any(t['decisionSource']!='search' or t.get('approximateBelief') or t.get('empty') for t in (a,b)):continue
                assert games['white'][ply][seat]==games['black'][ply][seat]
                report['comparedTurns']+=1
                if a['positions']!=b['positions']:
                    report['countDifferences']+=1
                    continue
                report['filterSeconds']+=a['beliefSeconds']
                report['v7Seconds']+=b['beliefSeconds']
                report['v7UpdatesOverOneSecond']+=int(b['beliefSeconds']>1)
    return report


def first_differences(folder, pairs):
    """Only compare trajectories while the actual game and both private prefixes agree."""
    counts=Counter()
    examples=[]
    for _,arms in sorted(pairs.items()):
        if set(arms)!={'filter','score'} or any(r['forfeit'] for r in arms.values()):
            continue
        games={}
        for mode,r in arms.items():
            with gzip.open(folder/'match'/r['id']/'replay.json.gz','rt') as f:
                games[mode]=json.load(f)['frames']
        counts['completedOnBoardPairs']+=1
        pos=next((i for i,(a,b) in enumerate(zip(games['filter'],games['score'])) if a['move']!=b['move']),None)
        if pos is None:
            counts['noDifferentAcceptedMove']+=1
            continue
        actor='white' if pos%2 else 'black'
        test=arms['score']
        if actor!=test['color']:
            counts['frozenOpponentMovedDifferentlyFirst']+=1
            continue
        counts['candidateMovedDifferentlyFirst']+=1
        with gzip.open(folder/'match'/test['id']/(actor+'.jsonl.gz'),'rt') as f:
            turns=list(map(json.loads,f))
        turn=turns[(pos-1)//2]
        assert turn['move']==games['score'][pos]['move']
        if turn.get('sightSignals',0):
            counts['candidateDifferenceWithContemporaneousSignal']+=1
        if turn.get('sightDirected',0):
            counts['candidateDifferenceWithContemporaneousDirectedWork']+=1
            examples.append(dict(scoreGame=test['id'],filterGame=arms['filter']['id'],ply=pos,
                                 filterMove=games['filter'][pos]['move'],scoreMove=turn['move'],
                                 signal=turn['sightDifference'],directedExpansions=turn['sightDirected']))
    return dict(counts=counts,cases=examples)


def review(folder):
    frozen = read(folder/'protocol.json')
    roster = {s['id']: s for s in read(folder/'match-roster.json')}
    assert len(roster)==300
    closed = folder/'match-closed.jsonl'
    by_mode = {name: Counter() for name in ('filter','score')}
    forfeits, errors, seen = [], [], set()
    pairs={}
    awaiting_fetch=[]
    for line in closed.read_bytes().splitlines(keepends=True) if closed.exists() else ():
        if not line.endswith(b'\n'):
            continue
        item = json.loads(line)
        if not item['ok']:
            errors.append(item)
            continue
        row = item['row']
        game_id, seat = row['id'], row['color']
        assert game_id not in seen
        seen.add(game_id)
        dest = folder/'match'/game_id
        needed=['spec.json','audited.json','replay.json.gz','receipt.json']
        needed.extend(c+'.jsonl.gz' for c in ('white','black') if c in row['seats'])
        if any(not (dest/file).is_file() for file in needed):
            if (folder/'result.json').is_file():
                raise ValueError('Final study must be fully fetched before audit: '+game_id)
            awaiting_fetch.append(game_id)
            continue
        spec = read(dest/'spec.json')
        assert spec == roster[game_id] and all(row[k]==val for k,val in spec.items())
        assert row==read(dest/'audited.json')
        with gzip.open(dest/'replay.json.gz','rt') as f:
            replay = json.load(f)
        assert replay['id']==game_id and replay['timeControl']==dict(baseSeconds=180,incrementSeconds=2)
        assert replay['result'] in ('1-0','0-1','1/2-1/2')
        white_points = {'1-0':1,'0-1':0,'1/2-1/2':.5}[replay['result']]
        points = white_points if seat=='white' else 1-white_points
        assert row['points']==points and row['forfeit']==replay.get('failedSide')
        assert row['plies']==len(replay['frames'])-1
        commands=read(dest/'receipt.json')['commands']
        seat_idx=int(seat=='black')
        assert ('FOGITOS_PRICE_SIGHTING=1' in commands[seat_idx])==(row['mode']=='score')
        assert 'FOGITOS_EXACT_BELIEF=1' in commands[seat_idx]
        opponent=commands[1-seat_idx]
        assert opponent[opponent.index('--brain')+1].endswith(frozen['frozenExperiment']+'/brain')
        assert not any(arg.startswith(('FOGITOS_EXACT_BELIEF=','FOGITOS_PRICE_SIGHTING=')) for arg in opponent)
        pairs.setdefault((row['seed'],seat),{})[row['mode']]=row
        totals=by_mode[row['mode']]
        totals.update(games=1,points=points)
        if row['forfeit']:
            forfeits.append(dict(id=game_id,mode=row['mode'],seat=seat,failed=row['forfeit'],points=points,
                                 plies=row['plies'],reason=row['reason']))
        else:
            totals.update(playedGames=1,playedPoints=points)
        totals.update(row['usage'])
    return dict(verified=len(seen)-len(awaiting_fetch),awaitingFetch=awaiting_fetch,errors=errors,arms=by_mode,forfeits=forfeits,
                firstDifferences=first_differences(folder,pairs),
                filterTiming=same_position_filter_timing(folder,pairs),
                completeOnBoardPaired=clean_paired_result(pairs,frozen['bootstrapSeed']))


if __name__=='__main__':
    folder=Path(sys.argv[1]) if len(sys.argv)>1 else STUDY
    print(json.dumps(review(folder),indent=2))
