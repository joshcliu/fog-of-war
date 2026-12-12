"""Verify the sealed payoff readouts and measure agreement with actually played replies."""
import gzip
import json
from pathlib import Path
from statistics import mean,median
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.rc1_concealment.study import grade,read


def main(base,dest):
    rows=[]
    for c in read(base/'selection.json'):
        sealed=read(base/(c['panel']+'-'+c['id']+'.json'))
        if not sealed['measured']:
            rows.append(dict(case=c['id'],missing=True));continue
        for k,g in sealed['decision']['concealment']['selected'].items():
            assert grade(g,c['side'])==sealed['groups'][k]
        frames=json.load(gzip.open(ROOT/c['directory']/'replay.json.gz','rt'))['frames']
        side=c['side'];idx=2*c['turn']+int(side=='black')
        board=referee.FowBoard()
        for f in frames[1:idx+1]:board.push(board.parse_uci(f['move']))
        assert referee.observation(board,board.turn)==frames[idx][side]
        move=sealed['decision']['choice']
        board.push(board.parse_uci(move))
        stored=move==frames[idx+1]['move']
        match=[]
        for key,groups in sealed['decision']['concealment']['selected'].items():
            for fen,world in groups['worlds'].items():
                b=referee.FowBoard(fen)
                if world['published']<=0 or b.fen(en_passant='fen')!=board.fen(en_passant='fen'):continue
                reply=frames[idx+2]['move'] if stored and idx+2<len(frames) else None
                common=sealed['groups'][key]['sharedReply'];values=world['values']
                match.append(dict(group=key,reply=reply,bestShared=common,bestOnThisBoard=min(values,key=values.get),
                    differenceOnThisBoard=values[common]-min(values.values()),actualReplyValue=values.get(reply)))
        rows.append(dict(case=c['id'],panel=c['panel'],side=side,ply=idx,move=move,archivedMove=frames[idx+1]['move'],matchedPublication=stored,
            lowerBound=sealed['lowerBound'],kingLowerBound=sealed['kingLowerBound'],covered=sealed['coveredMass'],
            timedOffPath=sealed['timedOffPath'],originalOffPath=sealed['archiveOffPath'],actualBoard=match))
    ok=[r for r in rows if not r.get('missing')]
    summary=dict(positions=len(rows),measured=len(ok),originalMoveReproduced=sum(r['matchedPublication'] for r in ok),
        actualBoardAmongInspected=sum(bool(r['actualBoard']) for r in ok),positionAndActualReply=sum(any(m['reply'] for m in r['actualBoard']) for r in ok),
        meanCapturedMass=mean(r['covered'] for r in ok),medianCapturedMass=median(r['covered'] for r in ok),
        keeperOnlyOverThreshold=sum(r['kingLowerBound']>=.01 for r in ok))
    with dest.open('x') as f:json.dump(dict(rows=rows,summary=summary),f,indent=2);f.write('\n')
    print(summary)


if __name__=='__main__':main(Path(sys.argv[1]),Path(sys.argv[2]))
