"""Drain-safe continuation using the frozen Misty Linux CPython 3.14 runtime."""
from collections import Counter
import gzip
import random
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_overnight_field import study
from benchmarks.v7_overnight_field.build import digest

field=study.field
command_v2=study.command
schedule_v2=field.bank.shared.schedule

def command(p,s,side,out,dest):
    argv=command_v2(p,s,side,out,dest)
    if side!=s['color'] and s['opponent']=='misty':
        python=str(ROOT/p['mistyPython'])
        i=argv.index(sys.executable)
        # The historical field ran this frozen Rust extension under CPython 3.14
        # and disabled THP for the process. Reproduce both for this seat.
        argv[i:i+1]=[python,'-Bu',str(ROOT/'benchmarks/misty_thp/launch.py'),'--mode','off','--',python]
    return argv

def reuse_build(p,out):
    original=ROOT/p['previousField']
    rec=field.read(original/'build.json')
    assert digest(original/'brain')==p['playingSha']==rec['brain']
    shutil.copytree(original/'sources',out/'sources')
    for name in ('brain','night-contract','reference-contract'):
        shutil.copy2(original/name,out/name)
    for name,h in rec['sources'].items():assert digest(out/'sources'/name)==h
    assert digest(out/'brain')==p['playingSha']
    for name,b in [('reference','reference-contract'),('night','night-contract')]:
        assert subprocess.check_output([out/b],text=True).strip()==rec['contracts'][name]
    version=subprocess.check_output([ROOT/p['mistyPython'],'-I','-S','-c','import sys; print(sys.implementation.name, *sys.version_info[:2])'],text=True).strip()
    assert version=='cpython 3 14',version
    return dict(rec,sourceStudy=p['previousField'],mistyRuntime=version)

def checked_game(p,dest):
    study.game(p,dest)
    row=field.read(dest/'audited.json')
    if row['forfeit']:
        with gzip.open(dest/'replay.json.gz','rt') as f:diag=json.load(f)['privateDiagnostics']
        if row['stage']=='runtime' or 'requires Linux CPython' in str(diag):
            raise RuntimeError('Opponent runtime failure; stop admissions. See preserved replay.')
    elif row['stage']=='runtime' and row['opponent']=='misty':
        opp='white' if row['color']=='black' else 'black'
        assert row['seats'][opp]['sources'].get('search',0)>0,'No genuine archived Misty move'

def execute(p,path):
    previous=ROOT/p['previousField']
    assert field.read(previous/'smoke-summary.json') and (previous/'admission-drain.json').is_file()
    inherited=p['inheritedRows']
    def schedule(specs,lanes,play,publish):
        old=[];remaining=[]
        for spec in specs:
            if spec['stage']=='replicate' and spec['id'] in inherited:
                d=previous/'replicate'/spec['id']
                assert field.read(d/'spec.json')==spec and digest(d/'audited.json')==inherited[spec['id']]
                row=field.read(d/'audited.json')
                assert row['opponent'] in ('v7','v6') and 'usage' in row
                item=dict(ok=True,row=row,source=str(d.relative_to(ROOT)))
                old.append(item);publish(item)
            else:remaining.append(spec)
        return old+schedule_v2(remaining,lanes,play,publish)
    standard_summary=study.panel_summary
    strata={}
    def summary(rows,modes,rivals,base,seed):
        result=standard_summary(rows,modes,rivals,base,seed)
        if set(modes)!={'v7','score','filter'}:return result
        cells={(r['mode'],r['opponent'],r['seed'],r['color']):r['points'] for r in rows}
        seeds=sorted({r['seed'] for r in rows})
        paired={mode:[sum(cells[mode,r,i,c]-cells[base,r,i,c] for r in rivals for c in study.SIDES)
                      /(2*len(rivals)) for i in seeds] for mode in modes}
        if rivals==['v7','v6']:
            strata.update(summary=result,paired=paired)
        elif rivals==['misty']:
            # Preserve the original three-opponent eligibility and diagnostics.
            # Misty now has independent openings, so bootstrap its stratum independently.
            previous=strata['summary']
            for mode in modes:
                old=previous[mode]; extra=result[mode]
                old['byOpponent'].update(extra['byOpponent'])
                old['usage']=dict(Counter(old['usage'])+Counter(extra['usage']))
                old['candidateForfeits']+=extra['candidateForfeits'];old['forfeits']+=extra['forfeits']
                old['delta']=(2*old['delta']+extra['delta'])/3
                a=strata['paired'][mode];b=paired[mode];rng=random.Random(seed)
                draws=sorted((2*sum(rng.choices(a,k=len(a)))/len(a)+sum(rng.choices(b,k=len(b)))/len(b))/3 for _ in range(4000))
                old['paired95']=[draws[99],draws[3899]]
            field.save(ROOT/p['output']/'replicate-combined-summary.json',previous)
        return result
    with patch.object(field.bank.shared,'schedule',schedule),patch.object(study,'panel_summary',summary),patch.object(study,'build',reuse_build),patch.object(study,'__file__',__file__):
        study.run(p,path)

if __name__=='__main__':
    path=Path(sys.argv[1]).resolve();p=field.read(path)
    limited=field.bank.shared.limited_bot
    with patch.object(field,'sha',digest),patch.object(study,'command',command),patch.object(
        field.bank.shared,'limited_bot',lambda parent,d,n,log:limited(parent,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']):execute(p,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:checked_game(p,Path(sys.argv[2]))
