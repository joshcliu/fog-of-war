"""Count exact geometric equivalence classes before sampling the original private pool."""
import json
from pathlib import Path
import subprocess
import tempfile
from benchmarks.compute_slot import compute_slot
from benchmarks.v7_bulk_overflow.diagnostic import FROZEN, ROOT, replace, reference
HERE=Path(__file__).resolve().parent
def run():
    out=ROOT/"results/local-v7-clock-world-census-2026-11-22-v1";out.mkdir(exist_ok=False)
    (out/"protocol.json").write_bytes((HERE/"diagnostic.json").read_bytes())
    source=replace(FROZEN.read_text(),"struct Pool {",'#include <iostream>\n'+(HERE/"census.inc").read_text()+"\nstruct Pool {")
    source=replace(source,"                if(!pool.overflow_sample)","                clock_census(next); std::exit(0);\n                if(!pool.overflow_sample)")
    source+="""
int main(int argc,char** argv){
    initialize();Pool p(std::string(argv[1])=="white",4000000);
    for(std::string line;std::getline(std::cin,line);){
        int status=line.rfind("move ",0)==0?fb_move(&p,line.c_str()+5):fb_observe(&p,line.c_str(),0);
        if(status)throw std::runtime_error(p.error);
    }
    return 2;
}
"""
    old=json.loads((ROOT/"results/local-v6-cold-reserve-2026-11-20-v1/protocol.json").read_bytes())
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        cpp=Path(tmp)/"census.cpp";cpp.write_text(source);bin=Path(tmp)/"census"
        subprocess.run(["c++","-O3","-std=c++17",cpp,"-o",bin],check=True)
        for c in old["cases"]:
            outp=subprocess.run([bin,c["side"]],input=reference.transcript(c),text=True,capture_output=True,check=True,timeout=180)
            groups,total,*hist=map(int,outp.stdout.split())
            assert total==4000001 and groups==sum(hist[1::2]) and total==sum(k*n for k,n in zip(hist[::2],hist[1::2]))
            rows.append(dict(case=c["id"],groups=groups,worlds=total,reduction=1-groups/total,histogram=dict(zip(hist[::2],hist[1::2]))))
    reduction=1-sum(r["groups"] for r in rows)/sum(r["worlds"] for r in rows)
    result=dict(cases=rows,pooledReduction=reduction,passes=reduction>=.25 and sum(r["reduction"]>=.25 for r in rows)>=3)
    reference.save(out/"result.json",result)
    print(result)
if __name__=="__main__":
    with compute_slot("Measure exact clock-equivalent boards at v7 cap"):run()
