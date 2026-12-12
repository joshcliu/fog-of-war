"""Compile the incremental White worker and replace its RC2 archive entries."""
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile, ZipInfo

from benchmarks.v7_belief_tail.engine_study import replace_once
from benchmarks.v8_color_sighting import package as parent

HERE = Path(__file__).resolve().parent
NAME = 'fogitos-v8-sighting-refinement-rc3.zip'
PARENT_SHA = '7dec3fd3da30f78a422f11672081996b050536bddae2c2d0393c1048d3f7f06a'


def compile_worker(out):
    src = out / 'sources'
    shutil.copytree(parent.WHITE / 'sources', src)
    shutil.copyfile(HERE / 'budget.hpp', src / 'sighting_budget.hpp')
    h = src / 'search.hpp'
    body = replace_once(h.read_text(), 'struct SightingRow {', '#include "sighting_budget.hpp"\nstruct SightingRow {')
    body = replace_once(body, 'bool parallel=true,double deadline=infinity) {',
                        'bool parallel=true,double deadline=infinity,double bank_at_search=0.) {')
    body = replace_once(body, 'int completed=0;std::vector<bool>', '''const bool refine_enabled=price && std::getenv("FOGITOS_SIGHTING_REFINEMENT")!=nullptr;
        double last_settle_pass=0.;
        int completed=0;std::vector<bool>''')
    body = replace_once(body, 'if(now()>=deadline)break;\n            try{iteration();',
                        'if(now()>=deadline)break;\n            const double pass_start=now();\n            try{iteration();')
    body = replace_once(body, 'record_support();if(!rounds&&now()>=settle_end)break;',
                        'record_support();last_settle_pass=now()-pass_start;if(!rounds&&now()>=settle_end)break;')
    body = replace_once(body, '        phase="final-policy";', (HERE / 'refine.inc').read_text()+'        phase="final-policy";')
    body = replace_once(body, '        if(price){\n            m.set("sightCalls"', '''        if(refine_enabled){
            m.set("refineBudget",allowance);m.set("refineSeconds",extra_elapsed);
            m.set("refinePasses",extra_passes);m.text("beforeRefinement",uci(actual->actions.at(ordinary_choice)));
            m.flag("refineChanged",ordinary_choice!=choice);
        }
        if(price){
            m.set("sightCalls"''')
    h.write_text(body)
    brain = src / 'brain.cpp'
    brain.write_text(replace_once(brain.read_text(), 'rounds,!rounds,deadline);', 'rounds,!rounds,deadline,bank-elapsed);'))
    subprocess.run(['c++','-std=c++17','-O3','-pthread',brain,'-o',out/'brain'],check=True)


def make_archive(previous, out, archive):
    if parent.sha(previous.read_bytes()) != PARENT_SHA:
        raise ValueError('Unexpected RC2 package')
    with ZipFile(previous) as z:
        files = {n:z.read(n) for n in z.namelist() if n != 'SHA256SUMS'}
    files['bin/brain-white'] = (out/'brain').read_bytes()
    for source in (out/'sources').iterdir():
        files['native-white/'+source.name] = source.read_bytes()
    router = files['bin/brain'].decode()
    files['bin/brain'] = replace_once(router, 'export FOGITOS_EXACT_BELIEF', 'export FOGITOS_SIGHTING_REFINEMENT=1 FOGITOS_EXACT_BELIEF').encode()
    files['launch.py'] = replace_once(files['launch.py'].decode(), 'checkpoint="white-sighting-rc2"', 'checkpoint="sighting-refinement-rc3"').encode()
    files['README.md'] = b'# Fogitos Sighting Refinement RC3\n\nWhite can spend up to 250 ms refining its strategy after expanding a reply directed by opponent sighting. Black plays submitted v7.\n\n' + files['README.md']
    files['SHA256SUMS'] = ''.join(f'{parent.sha(v)}  {k}\n' for k,v in sorted(files.items())).encode()
    with ZipFile(archive,'x') as z:
        for k,raw in sorted(files.items()):
            info=ZipInfo(k,(2026,11,25,0,0,0))
            info.create_system=3
            info.external_attr=(0o100755 if k.startswith('bin/') or k.endswith('.sh') else 0o100644)<<16
            z.writestr(info,raw)
    with ZipFile(archive) as z:
        assert z.testzip() is None and sum(i.file_size for i in z.infolist())<=512*1024**2
    assert archive.stat().st_size<=128*1024**2
    assert parent.sha(files['bin/brain-black'])==parent.BLACK_SHA
    return parent.sha(archive.read_bytes())
