"""Read a completed study directory and emit the paired result and diagnostic evidence."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
import hashlib
import json
import random
import gzip


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interval(pair_scores):
    generator = random.Random(27411)
    samples = sorted(mean(generator.choices(pair_scores, k=len(pair_scores))) for _ in range(20000))
    return [samples[499], samples[19499]]


def costly_exchanges(replay_path, candidate_color):
    """Post-hoc label. After our move plus their capture and our answer, how much was actually lost?"""
    with gzip.open(replay_path,'rt') as f:
        frames=json.load(f)['frames']
    worth = {'p':1,'n':3,'b':3,'r':5,'q':9}
    def lead(board):
        return sum(worth.get(p.lower(),0)*(1 if p.isupper() else -1) for p in board)
    result=Counter()
    for i in range(0,len(frames)-3):
        white=i%2==0
        board=frames[i+1]['board']
        dest=frames[i+2]['move'][2:4]
        piece=board[ord(dest[0])-97+8*(int(dest[1])-1)]
        if piece.lower() not in ('n','b','r','q') or piece.isupper()!=white:
            continue
        change=(lead(frames[i+3]['board'])-lead(frames[i]['board']))*(1 if white else -1)
        if change<=-3:
            result['candidate' if white==(candidate_color=='white') else 'opponent']+=1
    return result


def summarize(stage, count):
    root = Path(stage)
    rows = read(root / 'result.json')
    if len(rows)!=count: raise ValueError('Incomplete stage')
    pairs = defaultdict(dict)
    seats = defaultdict(list)
    telemetry = {}
    artifacts = {}
    exchanges=Counter()
    for row in rows:
        side = row['color']
        pair = row['pair']
        if side in pairs[pair] or row['infra'] or row['points'] is None:
            raise ValueError(row)
        pairrow={c:(r['candidateSeed'],r['opponentSeed']) for c,r in pairs[pair].items()}
        if pairrow and (row['candidateSeed'],row['opponentSeed']) not in pairrow.values():
            raise ValueError('Seeds differ by seat')
        pairs[pair][side]=row
        prefix=f'extension-{pair:03}-{side}'
        replay=root/'games'/f'{prefix}.json.gz'
        artifacts[str(replay)] = digest(replay)
        exchanges.update(costly_exchanges(replay,side))
        for bot in ('candidate','opponent'):
            path=root/'metrics'/f'{prefix}.{bot}.jsonl'
            artifacts[str(path)] = digest(path)
            for line in path.read_text().splitlines():
                r=json.loads(line)
                seats[bot].append(r)
    if any(set(p)!= {'black','white'} for p in pairs.values()): raise ValueError('Color imbalance')
    pair_scores=[mean(r['points'] for r in values.values()) for values in pairs.values()]
    for bot, turns in seats.items():
        search=[r for r in turns if 'expansions' in r]
        switches=[r for r in turns if r.get('kingOverride') and 'kingRiskBestWhole' in r]
        telemetry[bot]=dict(turns=len(turns),searched=len(search),
                         sources=dict(Counter(t.get('decisionSource') for t in turns)),
                         wholeTurnMedianSeconds=median(t['replySeconds'] for t in turns),
                         medianSearchSeconds=median(t['searchSeconds'] for t in search),
                         totalReplySeconds=sum(t['replySeconds'] for t in turns),
                         medianExpansions=median(t['expansions'] for t in search),
                         totalExpansions=sum(t['expansions'] for t in search),
                         totalIterations=sum(t['iterations'] for t in search),
                         medianIterations=median(t['iterations'] for t in search),
                         kingOverrides=sum(bool(r.get('kingOverride')) for r in turns),
                         overridesWithBothRisks=len(switches),
                         overridesIncreasingImmediateRisk=sum(r['kingRiskBestWhole']>r['kingRiskWhole']+.000001 for r in switches),
                         late=sum(t.get('discardedStale',0) for t in turns),
                         queued=sum(t.get('tacticalQueued',0) for t in search),
                         completed=sum(t.get('tacticalCompleted',0) for t in search),
                         turnsWithExtension=sum(t.get('tacticalCompleted',0)>0 for t in search))
    return dict(games=len(rows),points=sum(r['points'] for r in rows),
                wdl={str(k):sum(r['points']==k for r in rows) for k in (1,.5,0)},
                byColor={side:sum(r['points'] for r in rows if r['color']==side) for side in ('white','black')},
                failedSides=dict(Counter(r['failedSide'] for r in rows if r['failedSide'])),
                reasons=dict(Counter(r['reason'] for r in rows)),paired95=interval(pair_scores),
                telemetry=telemetry, costlyExchanges=dict(exchanges), rows=rows, artifactHashes=artifacts)


def main():
    work=Path('.')
    plan=read(work/'protocol.json')
    build=read(work/'build.json')
    baseline=Path(plan['opponentPackage'])
    candidate=Path(plan['candidatePackage'])
    if digest(baseline/'bin/brain')!=build['frozenBrain'] or digest(candidate/'bin/brain')!=build['changes']['bin/brain']:
        raise ValueError('Brain hashes changed during the study')
    for pkg in (baseline,candidate):
        for line in (pkg/'SHA256SUMS').read_text().splitlines():
            expected,name=line.split('  ',1)
            if digest(pkg/name)!=expected:
                raise ValueError(f'Package hash mismatch for {pkg.name}/{name}')
    lane_set={tuple(lane) for lane in read(work/'lanes.json')['lanes']}
    audits=[]
    for i in range(6):
        r=read(work/f'audit-{i}.json')
        if r.get('error') or not r['metrics'].get('auditActions'):
            raise ValueError(f'Unverified replay {i}: {r.get("error")}')
        m=r['metrics']
        r['actionValues']={}
        for row in m.pop('auditActions').split():
            move,*values=row.split(',')
            r['actionValues'][move]=dict(zip(('solver','searchRisk','beliefRisk','corrected'),map(float,values)))
        audits.append(r)
    screen=summarize('screen',24)
    for row in screen['rows']:
        lane=tuple(map(int,row['cpus'].split(',')))
        if (lane not in lane_set or len(lane)!=4
                or row['candidateSeed']!=plan['firstSeed']+row['pair']
                or row['opponentSeed']!=row['candidateSeed']+1000000):
            raise ValueError('Seed or lane mismatch')
    screen['minFinalClock']={side:min(r[side+'Clock'] for r in screen['rows']) for side in ('candidate','opponent')}
    screen['qualified']=(screen['points']>=15 and not screen['failedSides']
                         and min(screen['minFinalClock'].values())>=0)
    print(json.dumps(dict(protocol=plan,build=build,lanes=read(work/'lanes.json'),
                          safety=summarize('safety',2),screen=screen,audits=audits),indent=2))


if __name__=='__main__': main()
