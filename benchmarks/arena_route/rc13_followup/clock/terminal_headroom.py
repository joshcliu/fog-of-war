"""Post-game clock and one-ply survival audit of archived RC13-settings losses."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import tarfile

BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE.parents[1]/'vendor/mit-starter'))
import referee


def read_rows(path):
    with gzip.open(path,'rt') as f:return [json.loads(t) for t in f]


def audit(clock_file,policy_file,archives):
    clocks={(r['study'],f"{r['arm']}-{r['pair']:03d}-{r['color']}"):r for r in read_rows(clock_file)}
    policies={(study,slot):(columns,rows) for study,slot,columns,rows in read_rows(policy_file)}
    panel=defaultdict(Counter);examples=defaultdict(list);seen=set()
    for file in archives:
        with tarfile.open(file) as archive:
            for t in archive:
                path=Path(t.name)
                if not t.isfile() or not path.name.startswith('A3-') or not path.name.endswith('.json.gz'):continue
                study=path.parts[0] if len(path.parts)>1 else 'attack-confirm-v10'
                key=(study,path.name.split('.')[0])
                if key in seen:raise ValueError(('duplicate',key))
                seen.add(key)
                op=study.split('-')[-1]; stats=panel[op]
                c=clocks[key]
                if c['excluded']:stats['quarantined']+=1;continue
                g=json.loads(gzip.decompress(archive.extractfile(t).read()))
                color=c['color'];side=int(color=='black'); win='1-0' if not side else '0-1'
                if g['result']==win:stats['won']+=1;continue
                if g['result']=='1/2-1/2':stats['drawn']+=1;continue
                if g['result'] not in ('1-0','0-1'):raise ValueError(g['result'])
                stats['lost']+=1
                frames=g['frames'];ply=len(frames)-2
                if g['reason']!='King capturable' or ply%2!=side:continue
                clock=dict(zip(c['columns'],c['turns'][-1]));cols,rows=policies[key]
                q=dict(zip(cols,rows[-1]));move=frames[-1]['move'];n=ply//2+1
                if q['decision']!=n or q['move']!=move or abs(clock['bank']-frames[ply]['clocks'][side])>.0001:
                    raise ValueError(('terminal action/clock mismatch',key))
                board=referee.FowBoard()
                for frame in frames[1:ply+1]: board.push(board.parse_uci(frame['move']))
                if referee.make_frame(board,frames[ply]['clocks'],frames[ply]['move'])!=frames[ply]:
                    raise ValueError(('wrong pre-move board',key))
                ours=board.turn
                def exposed(action):
                    child=board.copy(stack=False);child.push(action);king=child.king(ours)
                    return child.king(not ours) is not None and king is not None and child.is_attacked_by(not ours,king)
                actions=referee.fow_moves(board)
                if not exposed(board.parse_uci(move)):raise ValueError(('wrong death label',key))
                safe=sum(not exposed(m) for m in actions)
                stats['kingExposedByOwnMove']+=1
                if safe:
                    stats['someImmediateEscape']+=1
                    stats['escapeWithBank30']+=clock['bank']>=30
                    stats['escapeWithBank60']+=clock['bank']>=60
                    small=0<(clock['positions'] or 0)<=32
                    stats['escapeWithSmallBelief']+=small
                    stats['escapeInTacticalScope']+=(small and n>=12 and clock['bank']>=12 and
                                                       q['decisionSource']=='search' and not q['kingOverride'])
                    examples[op].append(dict(slot=key[1],turn=n,move=move,legal=len(actions),survives=safe,
                        bank=clock['bank'],used=clock['refereeSeconds'],beliefSeconds=clock['beliefSeconds'],
                        source=q['decisionSource'],worlds=clock['positions'],kingOverride=q['kingOverride']))
    if seen!=set(clocks):raise ValueError('Incomplete archive')
    return dict(counts=panel,medianBankAtEscapableLoss={k:median(x['bank'] for x in v) for k,v in examples.items()},
                events=examples,hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [clock_file,policy_file,*archives]})


def join_risk(report, last_risk):
    records=read_rows(last_risk)
    joined={(r['opponent'],r['slot']):r for r in records}
    if len(joined)!=len(records) or len(joined)!=400:raise ValueError('Incomplete final risk export')
    result={}
    for opponent,events in report['events'].items():
        counts=Counter()
        for event in events:
            r=joined[opponent,event['slot']]
            if ((r['decision'],r['move'],r['positions'])!=(event['turn'],event['move'],event['worlds'])
                    or abs(r['bank']-event['bank'])>.0001):
                raise ValueError(('Wrong risk receipt',opponent,event['slot']))
            risk=r['kingRiskBestWhole'] if r['kingOverride'] else r['kingRiskWhole']
            if risk is None:
                counts['missingRisk']+=1
                continue
            counts['riskRecorded']+=1
            counts['allBoardsScanned']+=r['kingScanned']==r['positions']
            counts['positiveRisk']+=risk>0
            counts['atLeast05']+=risk>=.05
            counts['alternative05Safer']+=risk-r['kingRiskLeast']>=.05
        result[opponent]=counts
    return dict(counts=result,sourceSha256=hashlib.sha256(last_risk.read_bytes()).hexdigest())


if __name__=='__main__':
    if sys.argv[1]=='join-risk':
        dest,report,source=map(Path,sys.argv[2:])
        value=join_risk(json.loads(report.read_text()),source)
    else:
        dest,clocks,policies,*sources=map(Path,sys.argv[1:])
        value=audit(clocks,policies,sources)
    with dest.open('x') as f:json.dump(value,f,indent=2,allow_nan=False)
