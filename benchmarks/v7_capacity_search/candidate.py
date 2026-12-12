"""Build a research worker from the verified exact updater and seal its playing profile."""
import hashlib,json,shutil,subprocess
from pathlib import Path
from zipfile import ZipFile,ZipInfo

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
PARENT="c809cc4d1d8b590748d4b4a15fa48589d204548cc072c1c54e20ae8d818a9258"
BASE="results/sketch5-v7-exact-belief-200-2026-11-23-v1"
PROFILE={"FOGITOS_EXACT_BELIEF":"1","FOGITOS_WIDE_CAP":"1","FOGITOS_BANKED_SEARCH":"1"}
def digest(raw):return hashlib.sha256(raw).hexdigest()
def replace(s,old,new):
    if s.count(old)!=1:raise ValueError(old)
    return s.replace(old,new)

def build(out):
    base=ROOT/BASE
    receipt=json.loads((base/'build.json').read_bytes())
    for name,h in receipt['sources'].items():assert digest((base/'sources'/name).read_bytes())==h
    src=out/'sources';shutil.copytree(base/'sources',src)
    belief=src/'belief.cpp';s=belief.read_text()
    s=replace(s,"template<bool Batch, bool Collect>",(HERE/'budget.inc').read_text()+'\ntemplate<bool Batch, bool Collect>')
    s=replace(s,'        bool sampling = false;','        bool sampling = false;\n        size_t nextMemoryCheck = 65536;')
    s=replace(s,'            next.insert(child);\n            if (next.size() > pool.capacity) {','''            if (!next.insert(child).second) return;
            distinctPeak = std::max(distinctPeak, next.size());
            bool pressure = false;
            if (wideCap && next.size() >= nextMemoryCheck) {
                nextMemoryCheck += 65536;
                pressure = memoryPressure(next.size(), sizeof(State));
            }
            if (pressure) ++pressureCaps;
            if (pressure || next.size() > pool.capacity) {''')
    belief.write_text(s)
    brain=src/'brain.cpp';s=brain.read_text()
    s=replace(s,'opt.capacity=4000000;', 'opt.capacity=(wideCap && role=="candidate") ? 16000000 : 4000000;')
    s=replace(s,'                if(!empty && now()<deadline){','''                double available=std::max(0.,bank-elapsed);
                double target=1.;
                if (bankedSearch && current>=32 && !prefix) {
                    target+=std::clamp((available-30.)/60.,0.,1.);
                }
                target=std::min(target,std::max(.01,(available-.5)/2));
                if(!empty && now()<deadline){''')
    s=replace(s,'std::min(1.,std::max(.01,(bank-elapsed-.5)/2))','target')
    s=replace(s,'m.flag("combinedBelief",exactEngineEnabled);','''m.set("refinementTarget",target);m.set("capacityLimit",opt.capacity);
                m.set("pressureCaps",pressureCaps);m.set("distinctPeak",distinctPeak);
                m.flag("combinedBelief",exactEngineEnabled);''')
    brain.write_text(s)
    subprocess.run(['c++','-O3','-std=c++17','-pthread',str(brain),'-o',str(out/'brain')],check=True)
    return dict(parent=PARENT,brain=digest((out/'brain').read_bytes()),sources={f.name:digest(f.read_bytes()) for f in sorted(src.iterdir()) if f.is_file()})

def package(parent,out,dest):
    assert digest(parent.read_bytes())==PARENT
    receipt=json.loads((out/'build.json').read_bytes())
    with ZipFile(parent) as original:
        payload={n:original.read(n) for n in original.namelist() if n!='SHA256SUMS'}
        attrs={i.filename:i.external_attr for i in original.infolist()}
    for name,h in receipt['sources'].items():
        raw=(out/'sources'/name).read_bytes();assert digest(raw)==h;payload['native/'+name]=raw
    raw=(out/'brain').read_bytes();assert raw.startswith(b'\x7fELF') and digest(raw)==receipt['brain'];payload['bin/brain']=raw
    launch=payload['launch.py'].decode();key='        FOW_TACTICAL32="tactical",'
    payload['launch.py']=replace(launch,key,''.join('        '+k+'="'+v+'",\n' for k,v in PROFILE.items())+key).replace('checkpoint="fogitos-tactical32"','checkpoint="fogitos-cap16-search2-rc1"').encode()
    payload['README.md']=b'# Fogitos Cap16 Search2 RC1\n\nResearch challenger derived from submitted Fogitos v7. The launcher fixes the combined exact updater, guarded sixteen-million capacity, and up to two seconds of refinement. Run bash run.sh under the course bot protocol. Native Linux worker and reproducible sources are included.\n'
    payload['research-profile.json']=json.dumps(dict(parent=PARENT,settings=PROFILE,brain=receipt['brain']),sort_keys=True).encode()
    payload['SHA256SUMS']=''.join(f'{digest(raw)}  {n}\n' for n,raw in sorted(payload.items())).encode()
    if dest.exists():raise FileExistsError(dest)
    with ZipFile(dest,'x') as z:
        for name,raw in sorted(payload.items()):
            i=ZipInfo(name,(2026,11,23,0,0,0));i.create_system=3;i.external_attr=attrs.get(name,0o100644<<16);z.writestr(i,raw)
    with ZipFile(dest) as z:
        assert z.testzip() is None and z.read('bin/brain')==payload['bin/brain']
    return digest(dest.read_bytes())
