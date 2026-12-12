"""Offline PC symbolization; executed under the remote study compute lock."""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess

def analyze(game):
    traces=list(Path(game).glob('*-trace.jsonl'));assert len(traces)==1
    rows=[json.loads(s) for s in traces[0].read_text().splitlines()]
    metrics=[json.loads(s) for s in traces[0].with_name(traces[0].name.replace('-trace','-metrics')).read_text().splitlines()]
    assert [r['ply'] for r in rows]==[r['ply'] for r in metrics]
    symbols={}; profiles=[]; captured=[]
    addr2line=shutil.which('addr2line')
    for row,metric in zip(rows,metrics):
        profile=row['profile'];assert profile['dropped']==0,'CPU sample storage exhausted'
        counts=Counter(pc for pc,ns in profile['samples'])
        moduleCounts=Counter();top=[]
        for pc,count in counts.most_common():
            info=profile['addresses'][str(pc)];name=info['module'];base=info['base']
            moduleCounts[name]+=count
            if len(top)>=20:continue
            key=(name,pc-base if base is not None else pc)
            if key not in symbols:
                decoded=None
                if addr2line and name and Path(name).is_file():
                    r=subprocess.run([addr2line,'-C','-f','-e',name,hex(key[1])],capture_output=True,text=True,timeout=10)
                    if r.returncode==0:decoded=r.stdout.strip()
                symbols[key]=decoded
            top.append(dict(samples=count,module=name,offset=hex(key[1]),symbol=info['symbol'],decoded=symbols[key]))
        entry=dict(ply=row['ply'],samples=len(profile['samples']),decisionSeconds=metric['decisionSeconds'],
            budgetSeconds=metric['budgetSeconds'],resources=row['resources'],top=top,
            modules=dict(moduleCounts),strengthEvidence=False)
        profiles.append(entry)
        if metric['decisionSeconds']>metric['budgetSeconds']+.1:captured.append(entry)
    path=Path(game)/'pc-analysis.json';path.write_text(json.dumps(dict(profiles=profiles,captured=captured),indent=2)+'\n')
    return captured
