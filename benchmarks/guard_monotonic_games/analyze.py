"""Post-decision guard transitions and private-perspective game review."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(p):return json.loads(Path(p).read_text())


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--study',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    from benchmarks.public_prior_games.gameplay_review import inspect,threats,material
    from referee import FowBoard,fow_moves,observation
    assert not read(a.study/'terminal.json')['failed']
    records=[];transitions=[];totals={}
    for folder in sorted(a.study.glob('*/game')):
        record=inspect(folder);records.append(record)
        replay=read(folder/'replay.json');boards=[];board=FowBoard()
        for frame in replay['frames']:
            if frame['ply']:board.push_uci(frame['move'])
            boards.append(board.copy())
        for name in ('candidate','opponent'):
            side=record['white'] if name=='candidate' else not record['white']
            color='white'if side else'black';key=record['stage']+'-'+name
            total=totals.setdefault(key,Counter())
            rows=[json.loads(s)for s in (folder/(name+'-metrics.jsonl')).read_text().splitlines()]
            for row in rows:
                counts=(row.get('kingGuard')or{}).get('counts',{})
                for guard in row['guards']:
                    if not guard['completed'] or guard['input']==guard['output']:continue
                    total[guard['name']+' changed']+=1
                    input_count=counts.get(guard['input']);output_count=counts.get(guard['output'])
                    if not input_count or not output_count or min(input_count[0],output_count[0])==0:
                        total['unsupported comparison']+=1;continue
                    before=input_count[1]/input_count[0];after=output_count[1]/output_count[0]
                    total[guard['name']+(' increased'if after>before else' decreased'if after<before else' equal')]+=1
                    b=boards[row['ply']];legal={m.uci()for m in fow_moves(b)}
                    evidence=dict(game=record['id'],stage=record['stage'],actor=name,side=color,ply=row['ply'],
                        **guard,independentInputCount=input_count,independentOutputCount=output_count,
                        privateView=observation(b,side),materialBefore=material(b,side),
                        actualInputReplies=threats(b,guard['input'],side)if guard['input']in legal else None,
                        actualOutputReplies=threats(b,guard['output'],side)if guard['output']in legal else None,
                        samePruneSample=False)
                    transitions.append(evidence)
    assert len(records)==32
    result=dict(games=records,guardTransitions=transitions,guardCounts=totals,
        truthOnlyPostDecision=True,sampleCountsAreNotProbabilities=True,causalClaim=False)
    with a.output.open('x')as stream:json.dump(result,stream,indent=2);stream.write('\n')
    screen=[g for g in records if g['stage']=='screen']
    print(json.dumps(dict(games=len(screen),points=sum(g['score']for g in screen),guardCounts=totals,
        candidateEmptyDecisions=sum(g['actors']['candidate']['emptyBeliefDecisions']for g in screen),
        opponentEmptyDecisions=sum(g['actors']['opponent']['emptyBeliefDecisions']for g in screen),
        lossesWithEmptyBelief=sum(g['score']==0 and g['actors']['candidate']['emptyBeliefDecisions']>0 for g in screen)),indent=2))


if __name__=='__main__':main()
