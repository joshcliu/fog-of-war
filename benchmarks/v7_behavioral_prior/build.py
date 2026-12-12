"""Stage the opt-in entry prior on the submitted v7 sources."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

from benchmarks.v7_behavioral_prior.compile_table import HERE, OUT, PLAN, model
from benchmarks.v7_opening_clocks import prepared_reply_study as frozen


def stage(src):
    search=src/"search.hpp"
    code=search.read_text()
    code=frozen.replace(code,'#include "client.hpp"','#include <fstream>\n#include "client.hpp"')
    code=frozen.replace(code,'inline double value_visit','#include "entry.hpp"\ninline double value_visit')
    code=frozen.replace(code,'    bool king_sampling=false;', '''    BehavioralEntry* entry=nullptr;
    const std::string* entry_key=nullptr;
    bool king_sampling=false;''')
    code=frozen.replace(code,'        selector=std::make_shared<Info>', '''        if(entry && entry_key)entry->adjust(*entry_key,groups,me,history,previous_value);
        selector=std::make_shared<Info>''')
    search.write_text(code)
    shutil.copy2(HERE/"entry.hpp",src/"entry.hpp")
    brain=src/"brain.cpp"
    code=frozen.replace(brain.read_text(),'        bool empty=false;', '''        BehavioralEntry opening;
        if(role=="candidate")opening.load(std::getenv("FOGITOS_BEHAVIORAL_TABLE"));
        bool tracking=!opening.table.empty();
        const bool audit=std::getenv("FOGITOS_BEHAVIORAL_DETAIL")!=nullptr;
        std::string entry_key=side?"w":"b";
        bool empty=false;''')
    code=frozen.replace(code,'            Metrics m;std::string choice="-";','''            if(seq>11)tracking=false;
            if(tracking){
                if(actual!="-")entry_key+="|a:"+actual;
                for(const auto& v:views)entry_key+="|o:"+v;
            }
            Metrics m;std::string choice="-";''')
    code=frozen.replace(code,'                        auto result=bot->search->solve','''                        bot->search->entry=tracking?&opening:nullptr;
                        bot->search->entry_key=tracking?&entry_key:nullptr;
                        auto result=bot->search->solve''')
    code=frozen.replace(code,'choice=uci(result.first);m=std::move(result.second);',
                        '''choice=uci(result.first);m=std::move(result.second);
                        if(tracking)opening.log(m,audit);''')
    code=frozen.replace(code,'                    if(model)model->events.push_back(forced);',
                        '''                    if(tracking)entry_key+="|a:"+forced;
                    if(model)model->events.push_back(forced);''')
    brain.write_text(code)


def build():
    selected=model.read(model.ROOT/"submission/selected/current.json")
    archive=model.ROOT/selected["archive"]
    assert selected["arenaVersion"]==7 and model.hash_file(archive)==selected["sha256"]==PLAN["release"]
    pins=model.read(frozen.OUT/"build.json")
    assert model.hash_file(frozen.OUT/"pristine")==pins["pristine"] and model.hash_file(frozen.ENGINE)==pins["stockfish"]
    src=OUT/"sources"
    src.mkdir(exist_ok=True)
    with ZipFile(archive) as z:
        assert Path(frozen.player.__file__).read_bytes()==z.read("player.py")
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (src/Path(name).name).write_bytes(z.read(name))
            if name.startswith("benchmarks/") and name.endswith(".py"):
                p=OUT/"inference"/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(z.read(name))
        assert all(model.hash_file(frozen.MODEL/n)==sha256(z.read("model/"+n)).hexdigest() for n in ("0.npz","1.npz"))
    shutil.copy2(frozen.OUT/"pristine",OUT/"pristine")
    stage(src)
    shutil.copy2(HERE/"contract.cpp",src/"entry_contract.cpp")
    for cpp, binary in (("entry_contract.cpp","contract"),("brain.cpp","probe")):
        subprocess.run(["c++","-O3","-std=c++17","-pthread",src/cpp,"-o",OUT/binary],check=True)
    subprocess.run([OUT/"contract"],check=True)
    model.save(OUT/"build.json",dict(release=selected["sha256"],table=model.hash_file(OUT/"table.tsv"),
        probe=model.hash_file(OUT/"probe"),pristine=pins["pristine"],stockfish=pins["stockfish"],
        contract=model.hash_file(OUT/"contract"),sources={p.name:model.hash_file(p) for p in src.iterdir()},
        compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0]))


if __name__=="__main__":
    with model.compute_slot("Build and check v7 behavioral entry mass conservation"):
        build()
