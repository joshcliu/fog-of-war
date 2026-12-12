"""Export compact, move-aligned timing records from arena-route study files."""
from pathlib import Path
import gzip
import json
import sys

root=Path('/mnt/md0/jcliu/fow-arena-route/runs')
studies=sys.argv[1:] or ['attack-confirm-v10','attack-confirm-v9','attack-confirm-v8']
fields='beliefSeconds constructionSeconds searchSeconds engineSeconds kingCheckSeconds positions bank replySeconds decisionSource stoppedEarly engineBoards'.split()
with gzip.GzipFile(fileobj=sys.stdout.buffer,mode='wb') as out:
    for study in studies:
        for row in sorted((root/study/'games').glob('*.row.json')):
            r=json.loads(row.read_text())
            if study.startswith('attack-confirm') and r['arm']!='A3':continue
            stem=row.name.split('.')[0]
            replay=json.loads(gzip.decompress((row.parent/(stem+'.json.gz')).read_bytes()))
            trace=root/study/'metrics'/(stem+'.candidate.jsonl')
            metrics=[json.loads(l) for l in trace.read_text().splitlines()]
            i=int(r['color']=='black'); turns=[]; excluded=None
            for ply in range(i,len(replay['frames'])-1,2):
                before,after=replay['frames'][ply:ply+2]
                turn=ply//2
                if turn>=len(metrics):
                    excluded='short metric trace'; break
                m=metrics[turn]
                if m['decision']!=turn+1 or m['move']!=after['move'] or abs(before['clocks'][i]-m['bank'])>1e-4:
                    excluded='clock/action alignment at own turn '+str(turn+1);break
                span=before['clocks'][i]+replay['timeControl']['incrementSeconds']-after['clocks'][i]
                if span<0: raise ValueError('negative move cost')
                turns.append([round(span,6)]+[m.get(k) for k in fields])
            if excluded is None and len(metrics)!=len(turns) and not r['failedSide']:excluded='turn count mismatch'
            data=dict(study=study,arm=r['arm'],pair=r['pair'],color=r['color'],clock=replay['timeControl'],ending=replay['reason'],failedSide=r['failedSide'],columns=['refereeSeconds',*fields],excluded=excluded,turns=[] if excluded else turns)
            out.write((json.dumps(data,separators=(',',':'))+'\n').encode())
