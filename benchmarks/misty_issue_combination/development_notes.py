"""Passive, post-hoc notes for eight closed cohort games; no engine calls.

This is descriptive development evidence, not an independent experiment audit
or a test of a replacement policy. Full boards are opened only after play.
"""
import argparse
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_tactical_refresh.private_safety_review import material,placement,sha,slice_at

CASES = {
    ('a',82810006,'black',49): ('B','e2',['d3','c4']),
    ('b',82810006,'black',33): ('B','f4',['e5']),
    ('b',82810007,'white',58): ('r','d4',['e4','f4']),
    ('ab',82810006,'white',60): ('p','f6',[]),
    ('ab',82810006,'white',80): ('p','b4',[]),
}


def read(path):return json.loads(Path(path).read_text())
def square(name):return ord(name[0])-97+8*(int(name[1])-1)


def notes():
    output=ROOT/'results/sketch5-misty-issue-cohort-2026-11-11-v1'
    progress=read(output/'progress.json'); games=progress['games'][30:38]
    if len(games)!=8:raise ValueError('The fixed eight-game development window is incomplete')
    records=[];evidence={};cases=[]
    for game in games:
        arm,seed,side=(game[k] for k in ('arm','seed','color'))
        label=f'{arm}-screen-{seed}-{side}';folder=output/label/'game';stem=f'{seed}-{side}'
        replay_path=folder/(stem+'.json');trace=folder/(stem+'-metrics.jsonl')
        replay=read(replay_path);frames=replay['frames'];audit=read(folder/'audit.json')
        if game['failure'] or not audit['passed'] or replay['result']=='*':
            raise ValueError('Incomplete or failed game; do not conceal it')
        rows=[json.loads(line) for line in trace.read_text().splitlines()]
        for row in rows:
            if row['move']!=frames[row['ply']+1]['move']:
                raise ValueError('Decision and referee move differ')
        records.append(dict(arm=arm,seed=seed,color=side,score=game['score'],plies=game['plies'],
            reason=game['reason'],sources=dict(Counter(r['source'] for r in rows)),
            emergencyPlies=[r['ply'] for r in rows if r['source']=='emergency'],
            finalMaterial=material(frames[-1]['board'],side),
            finalDecision=slice_at(rows[-1],frames,side)))
        for row in rows:
            key=(arm,seed,side,row['ply'])
            if key not in CASES:continue
            piece,origin,path=CASES[key];ply=row['ply'];roots=[placement(f) for f in row['roots']]
            cases.append(dict(arm=arm,seed=seed,color=side,decision=slice_at(row,frames,side),
                actualNextMoves=[f['move'] for f in frames[ply+1:ply+7]],
                materialBalances=[material(frames[ply+n]['board'],side)['balance'] for n in (0,2,4,6)],
                postselectedReply=dict(piece=piece,origin=origin,interveningSquares=path,
                    originInCurrentView=frames[ply][side][square(origin)],
                    originPieceInRoots=sum(b[square(origin)]==piece for b in roots),
                    clearRayInRoots=sum(b[square(origin)]==piece and all(b[square(q)]=='-' for q in path) for b in roots),
                    geometryOnly=True,legalReplySimulation=False),
                guardTransitions=row['guards'],commitStages=row['commits']))
        for p in (replay_path,trace,folder/'audit.json',folder/'summary.json'):
            evidence[str(p.relative_to(ROOT))]=sha(p)
    # Confirm that the source read for guard semantics is the exact Python file
    # named in the Linux build manifest, rather than an unrelated local variant.
    local=ROOT/'.build/misty-macos-descendant-diagnostic-v1/source/src/fow_chess/engine_v2.py'
    manifest=read(ROOT/'results/sketch5-controlled-growth-2026-11-09-v2/manifest.json')
    expected=manifest['hashes']['.build/misty-controlled-growth-linux-20261109-v2/parent/source/src/fow_chess/engine_v2.py']
    if sha(local)!=expected:raise ValueError('Guard source differs from the frozen Linux parent')
    evidence[str(local.relative_to(ROOT))]=expected
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(),sourceProgressAt=progress['checkedAt'],
        ledgerWindow=[30,38],closedGames=len(records),games=records,developmentCases=cases,
        evidenceHashes=evidence,sourceSha256=sha(__file__),engineCalls=0,decisionReplays=0,
        independentAggregateAudit=False,candidateChanged=False,strengthEvidence=False,
        findings=[
            'B White82810007 input58: material guard changed Qf3-c6 to g2-g3; catastrophe guard then changed to Qf3-g4. Actual Rd4xg4 followed by h3xg4 lost four material points over the exchange. All24retained roots were searched, including one matching actual piece placement. This is not a missing-root-only explanation or proof the original move would win.',
            'B Black82810006 input33: material guard changed Qd7-c6 to Be7-d6. White Bf4xd6 followed; that bishop origin was present in31/32roots and its ray clear in29. The depth4refresh did not publish because one score was incomplete. No alternative continuation is certified.',
            'A Black82810006 input49: Qxa4-b5 took a pawn and allowed visible Be2xb5. All32roots contained that bishop and a clear ray. The optional guards were incomplete. Black nevertheless won the game, so a represented material loss is not itself a losing-policy label.',
            'AB White82810006 had one emergency at input22 and resumed search at24. Later knight/rook losses at60/80 occurred during search; the tactical refresh included the rook capture at80. This is not a game played permanently without belief.',
            'The source admits different material thresholds, samples and resampling criteria in successive guards. It does not enforce preservation of every previous guard choice. Observed overrides therefore need an explicit counterfactual policy test, not a silent correctness claim.'
        ],limitations=[
            'Cases were selected after seeing actions/outcomes and are development evidence only.',
            'Ray counts are postselected geometry, not legal-reply simulations or posterior probabilities.',
            'Matching piece placement does not certify castling, en-passant or history equality.',
            'Material ignores compensation, information and king-capture opportunities.',
            'No new parameters, guard, pruning rule, training labels or selection gate follows from these cases.'
        ])


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    report=notes()
    with args.output.open('x') as stream:json.dump(report,stream,indent=2);stream.write('\n')
    print(json.dumps(dict(closedGames=report['closedGames'],cases=len(report['developmentCases']),engineCalls=0)))


if __name__=='__main__':main()
