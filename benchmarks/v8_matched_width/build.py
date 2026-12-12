"""Add one fixed-work diagnostic turn to isolated copies of the two RC4 workers."""
import shutil
import tempfile
from pathlib import Path

from benchmarks.greek_gift_model.build_expert_forks import build as forkable
from benchmarks.v6_live_forks.controller import replace


def edit(path, changes):
    source = path.read_text()
    for old, new in changes:
        source = replace(source, old, new)
    path.write_text(source)


def build(plan, out):
    for side, original in plan["sourcesBySide"].items():
        dest = out / side
        dest.mkdir()
        with tempfile.TemporaryDirectory(dir=dest) as tmp:
            source = Path(tmp) / "input"
            shutil.copytree(original, source)
            edit(source / "brain.cpp", [
                ("std::string line;", "std::string line; size_t labWidth=0; uint64_t labSeed=0;"),
                ("            size_t seq,count;", '''
            if(line.rfind("LABWIDTH ",0)==0){
                std::istringstream args(line.substr(9));
                if(!(args>>labWidth>>labSeed) || (labWidth!=32 && labWidth!=256) || !bot)
                    throw std::runtime_error("bad width probe");
                std::cout<<"{\\"armed\\":true}"<<std::endl;
                continue;
            }
            size_t seq,count;'''),
                ("int rounds=prefix?4:opt.rounds;", '''int rounds=labWidth?54:(prefix?4:opt.rounds);
                        if(labWidth){
                            bot->search->min_worlds=labWidth;
                            bot->search->lab_width=true;
                            bot->search->lab_seed=labSeed;
                        }'''),
            ])
            edit(source / "search.hpp", [
                ("    size_t min_worlds;", '''    size_t min_worlds;
    bool lab_width=false;
    uint64_t lab_seed=0,lab_carry=0;'''),
                ("        size_t goal=std::min", '''        if(lab_width){
            lab_carry=1469598103934665603ULL;
            for(const auto& r:next){
                for(uint64_t v:{uint64_t(Hash{}(r.node->board)),uint64_t(r.node->histories[0]),uint64_t(r.node->histories[1])})
                    lab_carry=(lab_carry^v)*1099511628211ULL;
            }
        }
        size_t goal=std::min'''),
                ("draw(played,rng)", "(lab_width?[&](){RNG commit_rng(lab_seed);return draw(played,commit_rng);}():draw(played,rng))"),
                ('m.set("positions",belief.states.size());', '''if(lab_width){
            m.text("labCarry",std::to_string(lab_carry));
            m.set("labMain",completed);m.set("labCommitSeed",lab_seed);
        }
        m.set("positions",belief.states.size());'''),
            ])
            edit(source / "live.inc", [
                ("start+.12", "(lab_width?hard_deadline-.025:start+.12)"),
            ])
            forkable(source, dest)
