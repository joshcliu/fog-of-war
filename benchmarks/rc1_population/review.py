"""Audit the matched population comparison and reconstruct each decisive turn."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
from statistics import median
import sys
from zipfile import ZipFile
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.rc1_population.study import command, summarize, OPPONENTS, ARMS, SIDES
from benchmarks.rc1_paired_replies.review import classify_attacks
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock.study import sha,save
from benchmarks.v5_deadline_reserve.study import read


def audit_game(d,p,lanes):
    spec=read(d/'spec.json');score=read(d/'score.json');receipt=read(d/'receipt.json')
    assert all(score[k]==v for k,v in spec.items())
    seat=SIDES.index(spec['color']);roles=receipt['roles'];assert roles[seat]==spec['arm'] and roles[1-seat]==spec['opponent']
    placement=read(d/'worker/command.json')['cpuLane'];assert tuple(placement) in lanes
    compute=read(d/'worker/execution.json')
    assert compute['returncode']==0 and compute['peakProcessTreeRssBytes']<=8*2**30
    with gzip.open(d/'replay.json.gz') as f:g=json.load(f)
    assert g['id']==d.name and [g[s] for s in SIDES]==roles and receipt['clock']==[180,2]
    assert g['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
    frames=g['frames'];audit_frames(g,12 if spec['stage']=='safety' else 10000)
    pts=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(seat==0))
    assert (pts,g['reason'],g.get('failedSide'),len(frames)-1)==(score['points'],score['reason'],score['failedSide'],score['actions'])
    view=referee.FowBoard()
    for frame in frames[1:]:
        move=view.parse_uci(frame['move']);assert move in referee.fow_moves(view)
        view.push(move)
    with gzip.open(d/'isolation.json.gz') as f:events=json.load(f)
    startup=[json.loads(s) for s in (d/'startup.jsonl').read_text().splitlines()]
    traces={}
    for i,role in enumerate(roles):
        color=SIDES[i]
        assert {e['operation'] for e in events if e['side']==color}=={'freeze','resume'}
        assert [e['event'] for e in startup if e['label']==color]==['queued','acquired','released']
        expected=command(p,role,spec['seed']+int(i!=seat)*1000000,d/(color+'.jsonl'))
        if role=='reserve':expected[0]=str(ROOT/p['python'])
        remote='/mnt/md0/jcliu/fog-of-war/'
        assert [str(x).replace(str(ROOT)+'/',remote) for x in expected]==receipt['commands'][i]
        with gzip.open(d/(color+'.jsonl.gz'),'rt') as f: trace=list(map(json.loads,f))
        moves=[f['move'] for f in frames[i+1::2]];n=min(len(moves),len(trace))
        assert len(moves)-1<=len(trace)<=len(moves)+int(g.get('failedSide')==color)
        assert [r['move'] for r in trace[:n]]==moves[:n]
        traces[color]=trace[:n]
    focal=traces[spec['color']]
    assert dict(Counter(r.get('decisionSource','native') for r in focal))==score['candidateSources']
    counts,terminal=classify_attacks(g)
    if terminal:
        color=terminal['loser'];t=traces[color];index=(terminal['ply']-1)//2
        row=t[index] if index<len(t) else {}
        before=frames[-2]['board'];weights=dict(p=1,n=3,b=3,r=5,q=9)
        white=sum(weights.get(ch.lower(),0)*(1 if ch.isupper() else -1) for ch in before)
        terminal.update(materialBefore=white if color=='white' else -white,
                        positions=row.get('positions'),source=row.get('decisionSource','native' if row else 'unlogged'),
                        searched=row.get('rootWorlds'),overflows=row.get('overflowUpdates'))
    return dict(id=d.name,arm=spec['arm'],opponent=spec['opponent'],color=spec['color'],seed=spec['seed'],
                points=pts,ok=True,failedSide=g.get('failedSide'),reason=g['reason'],sources=score['candidateSources'],
                lane=placement,attacks=counts,terminal=terminal,peakGiB=compute['peakProcessTreeRssBytes']/2**30,
                elapsed=compute['elapsedSeconds'],replay=sha(d/'replay.json.gz'))


def main(out):
    p=read(out/'protocol.json')
    assert p==read(ROOT/'benchmarks/plans'/(out.name+'.json'))
    assert all(sha(ROOT/path)==digest for path,digest in p['hashes'].items())
    for path,expected in p['remoteHashes'].items():
        if (ROOT/path).is_file():assert sha(ROOT/path)==expected
    # The old executables were verified server-side by the runner before safety.
    # Stockfish is also independently available from the qualified checkpoint ZIP.
    with ZipFile(ROOT/'dist/fogitos-deadline-reserve-rc1.zip') as archive:
        assert sha256(archive.read('bin/stockfish14')).hexdigest()==p['remoteHashes'][p['stockfish']]
    lanes=set(map(tuple,read(out/'allocation.json')['lanes']))
    assert all(len(x)==4 for x in lanes) and len(set(sum((list(x) for x in lanes),[])))==len(lanes)*4
    matched=[json.loads(line) for line in (out/'completed-pairs.jsonl').read_text().splitlines()]
    assert len(matched)==78 and all(r['ok'] for r in matched)
    games=[];safety=[]
    for pair in matched:
        rows=[]
        for entry in pair['games']:
            d=out/entry['stage']/entry['id'];assert read(d/'score.json')==entry
            rows.append(audit_game(d,p,lanes))
        a,b=rows
        assert a['arm']!=b['arm'] and all(a[k]==b[k] for k in ('seed','color','opponent','lane'))
        (safety if entry['stage']=='safety' else games).extend(rows)
    assert len(safety)==len({r['id'] for r in safety})==12 and not any(r['failedSide'] for r in safety)
    assert len(games)==len({r['id'] for r in games})==144
    scores=summarize(games);assert scores==read(out/'summary.json')
    outcomes={}
    for arm in ARMS:
        group=[r for r in games if r['arm']==arm]
        losses=[r['terminal'] for r in group if r['terminal'] and r['terminal']['loser']==r['color']]
        clock=[t['bank'] for t in losses]
        outcomes[arm]=dict(boardKingLosses=len(losses),movesIntoDanger=sum(t['before']=='safeBeforeMove' for t in losses),
            lostWhileAhead=sum(t['materialBefore']>0 for t in losses),materialMedian=median(t['materialBefore'] for t in losses) if losses else None,
            opponentHiddenBeforeLoss=sum(all(not a['visible'] for a in t['attackers']) for t in losses),
            couldSurviveTrueBoard=sum(bool(t['truthSafeMoves']) for t in losses),
            sources=Counter(t['source'] for t in losses),medianBankAtKingLoss=median(clock) if clock else None)
    filenames={
        'sketch5-rc1-historical-population-2026-11-19-v1':'local-rc1-historical-population-review-2026-11-19.json',
        'sketch5-rc1-historical-replication-2026-11-19-v1':'local-rc1-historical-replication-review-2026-11-19.json',
    }
    save(ROOT/'results'/filenames[out.name],
         dict(verifiedSourceHashes=list(p['hashes']),serverOnlyArtifacts=[f for f in p['remoteHashes'] if not (ROOT/f).is_file()],
              safetyGames=len(safety),fullGames=len(games),lanes=len(lanes),scores=scores,losses=outcomes,games=games))
    print(json.dumps(dict(scores=scores,losses=outcomes)))


if __name__=='__main__':main(Path(sys.argv[1]).resolve())
