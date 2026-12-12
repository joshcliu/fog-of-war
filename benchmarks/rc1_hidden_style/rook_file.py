"""An exact private replay of the two-rook position identified in the terminal census."""
from pathlib import Path
import gzip
import json
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_hidden_style.created_exposure import OUT as BUILD
from benchmarks.submission_composition.study import save,sha

def main():
    source=ROOT/'results/sketch5-rc1-historical-replication-2026-11-19-v1/match/adaptive-1798733006-black-reserve'
    path=source/'replay.json.gz'
    with gzip.open(path,'rt') as stream:
        game=json.load(stream)
    frames=game['frames']
    side='black'
    lines=[side]
    for ply,frame in enumerate(frames[:-1]):
        lines.append('observe '+frame[side])
        if ply%2==1:
            lines.append('update '+str(frame['clocks'][1]))
            if ply+2<len(frames):
                lines.append('move '+frames[ply+1]['move'])
    with gzip.open(source/'black.jsonl.gz','rt') as stream:
        trace=json.loads(list(stream)[-1])
    assert trace['move']==frames[-1]['move']=='e6d5' and trace['positions']==237
    args=[str(BUILD/'probe'),'--mode','reference','--paper-v2','--capacity','4000000',
          '--overflow-sample','262144','--seed','1798733006','--worlds','256',
          '--seconds','1','--probe','transfer-replay']
    *updates,risks=map(json.loads,subprocess.check_output(args,text=True,input='\n'.join(lines+['risks'])+'\n').splitlines())
    assert all(not r['overflow'] for r in updates) and updates[-1]['positions']==trace['positions']
    selected={k:trace[k] for k in ('positions','strategy','iterations','bank','freshWorlds','rootWorlds','pmax','decisionSource')}
    save(BUILD/'rook-file-example.json',dict(game=sha(path),trace=sha(source/'black.jsonl.gz'),
         privateReplay=sha(BUILD/'probe'),metrics=selected,exposures=risks,compatibleBoards=trace['positions']))
    print(selected,'risk',risks['e6d5'],'choices',len(risks),'safe',[a for a in risks if not risks[a]])
if __name__=='__main__':
    main()
