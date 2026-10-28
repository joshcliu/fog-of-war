"""Latency-only Stockfish calibration on fixed saved board snapshots."""
import hashlib,json,time,sys,statistics
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT/'vendor/mit-starter')]
import chess.engine
from referee import FowBoard
OUT=ROOT/'results/adaptive-depth-2026-10-22';ENGINE=ROOT/'results/arena-openings-v1/reference/assets/stockfish14'
fixtures=[]
for seed in [45101,45102,45103]:
 p=ROOT/f'results/time-management-2026-10-21/clock-screen-{seed}/{seed}-white.json';r=json.loads(p.read_text());b=FowBoard()
 for f in r['frames']:
  if f['move']:b.push_uci(f['move'])
  if f['ply'] in [0,8,18,38]:fixtures.append({'replay':str(p.relative_to(ROOT)),'ply':f['ply'],'fen':b.fen(en_passant='fen')})
manifest={'purpose':'Select a bounded depth policy using latency only, not move quality or outcomes. Actual saved boards are offline fixtures, never inputs to a playing bot.','fixtures':fixtures,'depths':[1,2,4],'engineSha256':hashlib.sha256(ENGINE.read_bytes()).hexdigest(),'threads':1,'hashMB':16,'multiPV':256}
OUT.mkdir(exist_ok=True);(OUT/'latency-plan.json').write_text(json.dumps(manifest,indent=2)+'\n')
records=[]
with chess.engine.SimpleEngine.popen_uci(str(ENGINE),timeout=30) as e:
 e.configure({'Threads':1,'Hash':16})
 for i,f in enumerate(fixtures):
  for d in ([1,2,4],[4,1,2],[2,4,1])[i%3]:
   b=chess.Board(f['fen']);start=time.perf_counter();info=e.analyse(b,chess.engine.Limit(depth=d),multipv=256,game=object());elapsed=time.perf_counter()-start
   records.append({'fixture':i,'depth':d,'seconds':elapsed,'lines':len(info),'nodes':max(x.get('nodes',0) for x in info)})
   (OUT/'latency-profile.json').write_text(json.dumps({'manifest':manifest,'records':records},indent=2)+'\n')
for d in [1,2,4]:
 v=sorted(x['seconds'] for x in records if x['depth']==d);print(d,'median',statistics.median(v),'max',max(v),'mean',statistics.mean(v),flush=True)
