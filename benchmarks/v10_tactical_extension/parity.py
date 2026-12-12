"""Compare the first three recorded private turns at fixed serial work."""
import json, os, runpy, sys, time
from pathlib import Path
from types import SimpleNamespace

pkg=Path(sys.argv[1])
sys.path.insert(0,str(pkg))
os.chdir(pkg)
import player
for k,v in runpy.run_path(str(pkg/'launch.py'))['DEFAULTS'].items():
    os.environ.setdefault(k,v)
os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_PYTHON=sys.executable,
                  FOW_PRIOR_SCRIPT=str(pkg/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_MODEL=str(pkg/'model'),
                  OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
case=json.loads(Path('/mnt/md0/jcliu/fow-arena-route/runs/arena-top10/replay-v10/cases/mtvnae8m-140-0.json').read_text())
bot=player.Worker(SimpleNamespace(brain=str(pkg/'bin/brain'),engine=str(pkg/'bin/stockfish14'),seed=197413,rounds=4),'candidate','w')
rows=[]; last='-'
try:
    for seq,t in enumerate(case['turns'][:3],1):
        end=time.monotonic()+60
        bot.send(player.wire(seq,last,'-',180,end,t['views']))
        row=bot.read(end)
        if not row or row['choice']=='-': raise ValueError(row)
        rows.append({k:row[k] for k in ('choice','strategy','positions','iterations','expansions')})
        last=t['move']
finally:
    bot.close()
print(json.dumps(rows))
