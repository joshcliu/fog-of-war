"""Post hoc split of arena calibration and a cross-check on archived Linux fork origins."""
import gzip
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_field_hazard.review import aggregate, DEST, read, save
from benchmarks.rc1_king_risk.review import original_files

def main():
    exact=[v for v in read(DEST/'cases.json') if not v['overflows'] and v['forecast']['after']>0]
    out={'exploratory':'Post hoc split by existence of a safe alternative. Previously inspected historical forks differ in opponents and inclusion rule; neither panel is blind replication.'}
    for label,has in [('safeAlternative',True),('noSafeAlternative',False)]:
        out[label]=aggregate([v for v in exact if (v['witness']!='-')==has])
    selection={c['game']:c for c in read(ROOT/'results/sketch5-rc1-escape-action-forks-2026-11-19-v1/selection.json')['cases']}
    rows=[]
    for c in read(ROOT/'results/local-rc1-first-escape-exposures-2026-11-19.json')['cases']:
        i=c['game']; boundary=selection[i]['boundary']
        assert c['ply']==boundary+1 and c['escapeExposedWorlds']==0
        f,=original_files(i,'risk','replay.json.gz')
        with gzip.open(f,'rt') as stream: g=json.load(stream)
        assert g['frames'][boundary+1]['move']==c['original']
        terminal=boundary+1==len(g['frames'])-1
        lost=terminal and g['reason']=='King capturable' and g['result']==('0-1' if selection[i]['side']=='white' else '1-0')
        rows.append(dict(id=i,expected=c['originalExposedWorlds']/c['worlds'],observed=int(lost)))
    assert len(rows)==54
    out['archivedForks']=dict(origins=rows,expected=sum(r['expected'] for r in rows),observed=sum(r['observed'] for r in rows))
    save(DEST/'avoidable-risk-and-linux-forks.json',out)
    print({k:v for k,v in out['archivedForks'].items() if k!='origins'})

if __name__=='__main__':main()
