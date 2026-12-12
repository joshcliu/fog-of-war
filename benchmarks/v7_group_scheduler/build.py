"""Compose an opt-in scheduler on the archived Linux v7 sources."""
from pathlib import Path
from hashlib import sha256
import json
import shutil
import subprocess
import sys
from zipfile import ZipFile, ZipInfo

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from benchmarks.v7_belief_tail import engine_study as engine
from benchmarks.v6_tactical_sampler import package_release
from benchmarks.v7_hidden_mobility import field

BASE=ROOT/'results/sketch5-v7-exact-belief-200-2026-11-23-v1'
MODES=('uniform','geometry','learned')
PROFILE='FOGITOS_GROUP_SCHEDULER'
replace=engine.replace_once

def build(out,weights):
    src=out/'sources';shutil.copytree(BASE/'sources',src)
    receipt=json.loads((BASE/'build.json').read_bytes())
    for name,h in receipt['sources'].items():assert engine.digest(src/name)==h,name
    shutil.copy2(HERE/'group.hpp',src/'group.hpp')
    (src/'group_weights.hpp').write_text(weights)
    search=src/'search.hpp';s=search.read_text()
    s=replace(s,'    void construct(const Pool& belief,Hist history)', '    bool previewRoots=false;\n    void construct(const Pool& belief,Hist history)')
    s=replace(s,'        std::vector<SampledState> picked;', '        if(previewRoots)wanted=std::max(wanted,size_t(2));\n        std::vector<SampledState> picked;')
    search.write_text(s)
    brain=src/'brain.cpp';s=brain.read_text()
    s=replace(s,'#include "adaptive.hpp"','#include "adaptive.hpp"\n#include <future>\n#include "group_weights.hpp"\n#include "group.hpp"')
    s=replace(s,'        bool empty=false;', '''        const char* groupEnv=std::getenv("FOGITOS_GROUP_SCHEDULER");
        const std::string requested=groupEnv?groupEnv:"";
        const int groupMode=role!="candidate"?-1:requested=="learned"?2:requested=="geometry"?1:requested=="uniform"?0:-1;
        std::string groupPriorView;
        bool empty=false;''')
    s=replace(s,'                auto started=now();','''                auto started=now();
                bool earlyPolicy=false;size_t familyCount=0,previewCount=0;
                double groupSecs=0,exactSeconds=0,earlySearchSeconds=0;''')
    s=replace(s,'                    bot->spare->record(false,v);','                    bot->spare->record(false,v);\n'+(HERE/'overlap.inc').read_text())
    s=replace(s,'if(!empty && now()<deadline){','if(!earlyPolicy && !empty && now()<deadline){')
    s=replace(s,'m.flag("combinedBelief",exactEngineEnabled);','''if(groupMode>=0){
                    m.set("groupMode",groupMode);m.set("groupFamilies",familyCount);m.set("groupPreview",previewCount);
                    m.set("groupSurveySeconds",groupSecs);m.set("groupExactSeconds",exactSeconds);
                    m.set("groupEarlySearchSeconds",earlySearchSeconds);m.flag("groupPolicy",earlyPolicy);
                }
                m.flag("combinedBelief",exactEngineEnabled);''')
    brain.write_text(s)
    subprocess.run(['c++','-O3','-std=c++17','-pthread',brain,'-o',out/'brain'],check=True)
    return dict(brain=engine.digest(out/'brain'),sources={f.name:engine.digest(f) for f in src.iterdir() if f.is_file()})

def package(parent,out,mode):
    assert mode in MODES and engine.digest(parent)=='c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258'
    receipt=field.read(out/'build.json')
    with ZipFile(parent) as z:
        payload={n:(z.getinfo(n).external_attr,z.read(n)) for n in z.namelist() if n!='SHA256SUMS'}
    for name,h in receipt['sources'].items():
        raw=(out/'sources'/name).read_bytes();assert sha256(raw).hexdigest()==h
        payload['native/'+name]=(0o100644<<16,raw)
    raw=(out/'brain').read_bytes();assert raw.startswith(b'\x7fELF') and sha256(raw).hexdigest()==receipt['brain']
    payload['bin/brain']=(0o100755<<16,raw)
    attr,code=payload['launch.py'];code=replace(code.decode(),'        FOW_TACTICAL32="tactical",',f'        {PROFILE}="{mode}",\n        FOW_TACTICAL32="tactical",')
    code=replace(code,'checkpoint="fogitos-tactical32"',f'checkpoint="fogitos-group-{mode}-research"')
    compile(code,'launch.py','exec');payload['launch.py']=(attr,code.encode())
    payload['README.md']=(0o100644<<16,f'# Fogitos group search ({mode})\n\nPlayable research candidate from Fogitos v7. Run bash run.sh under the course protocol. An early search on verified boards overlaps the full belief update on large turns.\n'.encode())
    payload['SHA256SUMS']=(0o100644<<16,''.join(f'{sha256(raw).hexdigest()}  {n}\n' for n,(_,raw) in sorted(payload.items())).encode())
    path=out/f'fogitos-group-{mode}-rc1.zip'
    with ZipFile(path,'x') as archive:
        for n,(attr,raw) in sorted(payload.items()):
            entry=ZipInfo(n,(2026,11,23,0,0,0));entry.create_system=3;entry.external_attr=attr
            archive.writestr(entry,raw)
    with ZipFile(path) as z:
        assert z.testzip() is None
        for line in z.read('SHA256SUMS').decode().splitlines():
            h,n=line.split('  ',1);assert sha256(z.read(n)).hexdigest()==h
    return dict(archive=path.name,sha256=engine.digest(path),mode=mode,brain=receipt['brain'])
