"""Verify sealed per-position scores and describe where root selection had leverage."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import numpy as np
from benchmarks.v6_simulated_belief.study import sha, save


def mean_games(rows,arm,metric):
    games=defaultdict(list)
    for r in rows:
        score=r['metrics'][arm][metric]
        if score is not None:games[r['game']].append(score)
    return float(np.mean([np.mean(v) for v in games.values()])) if games else None


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('results',type=Path)
    args=parser.parse_args(); root=args.results
    result=json.loads((root/'result.json').read_text())
    assert result['positionsHash']==sha(root/'positions.json')
    rows=json.loads((root/'positions.json').read_text())
    protocol=json.loads((root/'protocol.json').read_text())
    roster={g['sha256']:g for g in json.loads(Path(protocol['roster']).read_text())}
    for r in rows:
        assert r['candidateBoards']==min(512,r['pool'])
        for metric,ceiling in r['metrics']['ceiling'].items():
            if ceiling is None:continue
            for arm in ('fork','ordinary','parent','uniform'):
                assert 0<=r['metrics'][arm][metric]<=ceiling+1e-12
        if r['candidateBoards']<=32:
            assert all(r['metrics']['ordinary']==r['metrics'][a] for a in ('fork','parent','uniform'))
    primary=[r for r in rows if 'silent' in r['panels']]
    audit=dict(phasePositions=len(rows),silentPositions=len(primary),silentWide=sum(r['pool']>32 for r in primary),
               silentEmpty=sum(r['pool']==0 for r in primary),byOpponent={},examples={})
    for style in sorted({r['opponent'] for r in primary}):
        rr=[r for r in primary if r['opponent']==style]
        audit['byOpponent'][style]=dict(games=len({r['game'] for r in rr}),positions=len(rr),coverage={
            m:{a:mean_games(rr,a,m) for a in ('ordinary','fork','parent','uniform','ceiling')}
            for m in ('king','threat')})
    for metric in ('king','threat'):
        rr=[r for r in primary if r['metrics']['fork'][metric] is not None]
        def delta(r):return r['metrics']['fork'][metric]-r['metrics']['ordinary'][metric]
        def describe(r):
            return dict(path=roster[r['game']]['path'],side=roster[r['game']]['side'],ply=r['ply'],pool=r['pool'],
                        actualReplies=r['trueThreats'],ordinary=r['metrics']['ordinary'][metric],fork=r['metrics']['fork'][metric])
        audit['examples'][metric]=dict(above=sum(delta(r)>1e-9 for r in rr),below=sum(delta(r)<-1e-9 for r in rr),
            tied=sum(abs(delta(r))<=1e-9 for r in rr),best=describe(max(rr,key=delta)) if rr else None,
            worst=describe(min(rr,key=delta)) if rr else None)
    save(root/'coverage-audit.json',audit)


if __name__=='__main__':main()
