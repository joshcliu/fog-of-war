"""Build White's RC5 worker from frozen RC2 and seal both seats in one archive."""
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

from benchmarks.v7_belief_tail.engine_study import replace_once
from benchmarks.v8_sighting_refinement.build import PARENT_SHA, parent

HERE = Path(__file__).resolve().parent
NAME = 'fogitos-v8-private-reply-rc5.zip'
FLAG = 'FOGITOS_PRIVATE_SIBLING_REPLY'


def sources(out):
    src = out / 'sources'
    shutil.copytree(parent.WHITE / 'sources', src)
    path = src / 'search.hpp'
    body = replace_once(path.read_text(), 'price_sightings(const std::vector<SightingRow>& rows)',
                        'price_sightings(const std::vector<SightingRow>& rows, bool private_sibling=false)')
    # A sibling can have just one sighting within its group. It still needs the
    # common best response across all worlds producing that sighting.
    body = replace_once(body, 'if(views.size()<2) continue;', '''if(views.size()==1){
            if(private_sibling){
                const size_t best=sighting_best(rows,members).front();
                for(auto i:members)result[i]={best,best,0.};
            }
            continue;
        }''')
    body = replace_once(body, 'int calls=0, pairs=0, probes=0, directed=0, signals=0;',
                        'int calls=0, pairs=0, probes=0, directed=0, signals=0;\n        int siblingChecks=0, siblingChanges=0, siblingExpansions=0;')
    body = replace_once(body, 'const auto advice=price_sightings(rows);',
                        f'const bool private_sibling=std::getenv("{FLAG}")!=nullptr;\n        const auto advice=price_sightings(rows,private_sibling);')
    anchor = 'size_t best=std::max_element(values.begin(),values.end())-values.begin();'
    body = replace_once(body, anchor, anchor + '''
            const bool changed=private_sibling && advice[other].after!=best;
            if(private_sibling)best=advice[other].after;''')
    body = replace_once(body, 'work.directed+=expand(replies[row]->children.at(b),engine);',
                        '''bool expanded=expand(replies[row]->children.at(b),engine);
                work.directed+=expanded;
                if(row==other && private_sibling){
                    ++work.siblingChecks;
                    work.siblingChanges+=changed;
                    work.siblingExpansions+=changed && expanded;
                }''')
    anchor = 'm.set("sightDirected",sight.directed);'
    body = replace_once(body, anchor, f'''if(std::getenv("{FLAG}")){{
                m.set("siblingChecks",sight.siblingChecks);
                m.set("siblingChanges",sight.siblingChanges);
                m.set("siblingExpansions",sight.siblingExpansions);
            }}
            ''' + anchor)
    path.write_text(body)
    return src


def compile_worker(out):
    src = sources(out)
    subprocess.run(['c++','-std=c++17','-O2','-pthread','-I',src,HERE/'contracts.cpp','-o',out/'contract'],check=True)
    subprocess.run([out/'contract'],check=True)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)


def archive(previous, out, dest):
    if parent.sha(previous.read_bytes()) != PARENT_SHA:
        raise ValueError('Wrong RC2 archive')
    with ZipFile(previous) as z:
        entries = z.infolist()
        files = {info.filename:z.read(info) for info in entries}
    files['native-white/search.hpp'] = (out/'sources/search.hpp').read_bytes()
    files['bin/brain-white'] = (out/'brain').read_bytes()
    files['bin/brain'] = replace_once(files['bin/brain'].decode(), 'export FOGITOS_EXACT_BELIEF',
                                     'export '+FLAG+'=1 FOGITOS_EXACT_BELIEF').encode()
    files['launch.py'] = replace_once(files['launch.py'].decode(), 'checkpoint="white-sighting-rc2"',
                                      'checkpoint="private-reply-rc5"').encode()
    files['README.md'] = (b'# Fogitos Private Reply RC5\n\nWhite compares its two leading moves using replies '
        b'conditioned on the simulated defender history, visible board and legal move list. Black runs the '
        b'submitted v7 worker. Build and launch with the packaged build.sh and run.sh.\n')
    files['SHA256SUMS'] = ''.join(f'{parent.sha(v)}  {k}\n' for k,v in sorted(files.items()) if k!='SHA256SUMS').encode()
    with ZipFile(dest,'x') as z:
        for info in entries:z.writestr(info,files[info.filename])
    with ZipFile(dest) as z:
        assert z.testzip() is None and sum(i.file_size for i in z.infolist())<=512*1024**2
    assert dest.stat().st_size<=128*1024**2 and parent.sha(files['bin/brain-black'])==parent.BLACK_SHA
    return parent.sha(dest.read_bytes())
