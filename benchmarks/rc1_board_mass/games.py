"""Compare a solver that prices every represented current board with RC1 and submitted v5."""
import gzip,json,os,random,shutil,subprocess,sys
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_population import study as population
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.v5_deadline_reserve.ablation import command as native_command
from benchmarks.v5_deadline_reserve.contracts import run as check_deadline
from benchmarks.v5_deadline_reserve.study import read
FLAG="FOGITOS_BOARD_MASS"

def command(p,role,seed,log,rounds=0,enabled=True):
    args=native_command(p,role,seed,log,rounds)
    return ["/usr/bin/env",FLAG+"="+str(int(enabled)),*args] if role=="candidate" else args

def build(p,out):
    parent=(ROOT/p["reserveBrain"]).parent;src=out/"sources";src.mkdir()
    for name,digest in read(parent/"build.json")["sources"].items():
        assert shared.sha(parent/"sources"/name)==digest
        shutil.copyfile(parent/"sources"/name,src/name)
    path=src/"search.hpp"
    code=replace(path.read_text(),"    bool paper_v2=false;",(HERE/"weights.inc").read_text()+"\n    bool paper_v2=false;")
    code=replace(code,"        selector=std::make_shared<Info>",'''        if(board_mass_enabled)board_mass.prepare(groups,me,history,hard_deadline);
        selector=std::make_shared<Info>''')
    code=replace(code,"        return result;\n    }\n    std::vector<Root> harvest",'''        if(gadget && board_mass_enabled)board_mass.apply(result);
        return result;
    }
    std::vector<Root> harvest''')
    marker='        m.set("constructionSeconds",constructed-start);'
    path.write_text(replace(code,marker,'''        if(board_mass_enabled){
            m.flag("boardMass",true);m.set("distinctMassBoards",board_mass.distinct);
            m.set("currentMassHistories",board_mass.slots.size());
            auto original=WeightedRoots{};
            for(const auto& group:groups)for(size_t i=0;i<group.roots.size();++i)
                original.emplace_back(group.roots[i].node,group.reach*group.chance[i]);
            auto priced=original;board_mass.apply(priced);
            double l1=0.,total=0.,restored=0.;size_t gained=0;
            for(auto [i,f]:board_mass.slots){
                double a=original[i].second,b=priced[i].second;
                l1+=std::abs(a-b);total+=a;
                if(a==0. && b>0.){++gained;restored+=b;}
            }
            m.set("massVariation",total?l1/(2*total):0.);
            m.set("restoredMassShare",total?restored/total:0.);m.set("newPositiveRoots",gained);
        }
'''+marker))
    path=src/"brain.cpp";marker="                if(!empty && now()<deadline){"
    path.write_text(replace(path.read_text(),marker,'''                const char* mass_option=std::getenv("FOGITOS_BOARD_MASS");
                bot->search->board_mass_enabled=mass_option && std::string(mass_option)=="1";
'''+marker))
    compiler=["c++","-std=c++17","-O3","-pthread"]
    subprocess.run([*compiler,src/"brain.cpp","-o",out/"brain"],check=True)
    subprocess.run([*compiler,"-I",src,HERE/"contracts.cpp","-o",out/"contracts"],check=True)
    contracts=subprocess.check_output([out/"contracts"],text=True).strip()
    shared.save(out/"build.json",dict(binary=shared.sha(out/"brain"),contracts=contracts,
                sources={f.name:shared.sha(f) for f in src.iterdir()}))

def qualify(p,out):
    build(p,out);parity={}
    for role in ("reserve","candidate"):
        log=out/(role+"-off.jsonl")
        g=referee.run_match(command(p,role,p["safetySeed"],log,4,False),
            [sys.executable,str(ROOT/"vendor/mit-starter/baseline.py"),"--seed","483"],max_plies=10)
        assert not g.get("failedSide")
        rows=list(map(json.loads,log.read_text().splitlines()));assert len(rows)>=3 and all("boardMass" not in r for r in rows)
        parity[role]=[{k:r[k] for k in ("move","positions","strategy","rootWorlds","iterations","expansions")} for r in rows]
    assert parity["candidate"]==parity["reserve"]
    with patch.dict(os.environ,{FLAG:"1"}): deadline=check_deadline(out/"brain",ROOT/p["stockfish"])
    shared.save(out/"qualification.json",dict(parity=parity,deadline=deadline))

def work(side,path,enabled):
    with gzip.open(path/(side+".jsonl.gz"),"rt") as stream:
        rows=[r for r in map(json.loads,stream) if r.get("decisionSource","search")=="search"]
    for r in rows:
        assert bool(r.get("boardMass"))==enabled
        if enabled:
            assert 0<r["distinctMassBoards"]<=r["currentMassHistories"]==r["rootWorlds"]
            assert 0<=r["restoredMassShare"]<=r["massVariation"]+1e-8<=.25000002
    return dict(moves=len(rows),iterations=sum(r["iterations"] for r in rows),expansions=sum(r["expansions"] for r in rows),
                differentMass=sum(r.get("massVariation",0)>1e-9 for r in rows),
                positiveRestored=sum(r.get("newPositiveRoots",0)>0 for r in rows),
                variationSum=sum(r.get("massVariation",0) for r in rows),restoredShareSum=sum(r.get("restoredMassShare",0) for r in rows))

def play(p,d):
    with patch.object(population,"command",command):population.play(p,d)
    score=read(d/"score.json")
    shared.save(d/"game.json",dict(**score,work={s:work(s,d,s==score["color"]) for s in population.SIDES}))

def main(path):
    p=read(path);out=ROOT/p["output"]
    if len(sys.argv)>2:play(p,Path(sys.argv[2]));return
    for name,digest in (p["hashes"]|p["remoteHashes"]).items():assert shared.sha(ROOT/name)==digest,name
    out.mkdir(exist_ok=False);shared.save(out/"protocol.json",p)
    qualify(p,out)
    alloc=shared.hardware(p["resources"],32);shared.save(out/"allocation.json",alloc);shared.bounded.LANES=alloc["lanes"]
    (out/"slots").mkdir()
    for i in range(6):(out/"slots"/str(i)).touch()
    def one(spec,lane):
        d=out/spec["stage"]/spec["id"];d.mkdir(parents=True);shared.save(d/"spec.json",spec)
        run=shared.bounded.run_logged([sys.executable,"-Bu",__file__,path,d],d/"worker",lane,timeout=2400)
        if run["returncode"]: raise RuntimeError((d/"worker/stderr.txt").read_text()[-1600:])
        return read(d/"game.json")
    def log(row):
        with (out/"completed.jsonl").open("a") as stream:print(json.dumps(row),file=stream)
        print(row["id"],row.get("points"),row.get("error",""),flush=True)
    for stage,first,count in (("safety",p["safetySeed"],1),("match",p["firstSeed"],p["pairs"])):
        cases=[dict(stage=stage,id=f"{op}-{seed}-{side}",seed=seed,color=side,arm="candidate",opponent=op)
               for seed in range(first,first+count) for side in population.SIDES for op in ("reserve","frozen")]
        random.Random(first).shuffle(cases);rows=shared.schedule(cases,alloc["lanes"],one,log)
        assert len(rows)==len(cases) and all(r["ok"] for r in rows)
        if stage=="safety":
            assert all(not r["failedSide"] for r in rows)
            assert sum(r["work"][r["color"]]["differentMass"] for r in rows)>0
    panels={op:shared.stats([r for r in rows if r["opponent"]==op]) for op in ("reserve","frozen")}
    shared.save(out/"summary.json",dict(panels=panels,advance=all(s["closed"]==24 and s["points"]>=15 and s["forfeits"]==0 for s in panels.values())))
if __name__=="__main__":main(Path(sys.argv[1]).resolve())
