"""Build the opt-in solver against the archived witness-instrumented v6 worker."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace

HERE = Path(__file__).resolve().parent


def build(base, out, fixture=True):
    src = out / "sources"
    shutil.copytree(base, src)
    path = src / "search.hpp"
    code = replace(path.read_text(), "    TurnGeometry* geometry=nullptr;",
                   (HERE / "coverage.inc").read_text() + "\n    bool require_covered=false;\n    TurnGeometry* geometry=nullptr;")
    code = replace(code, "        size_t goal=std::min(", """        if(require_covered && in_actual<min_worlds)
            throw std::logic_error("carried count fell below the root target");
        size_t goal=std::min(""")
    path.write_text(code)
    path = src / "brain.cpp"
    code = replace(path.read_text(), 'flag("FOW_WITNESS_GEOMETRY")', 'flag("FOW_COVERED_SOLVE")')
    code = replace(code, "int main(int argc", (HERE / "early.hpp").read_text() + "\nint main(int argc")
    code = replace(code, "if(bot)bot->evaluators.front()->audit_order=audit;",
                   "if(bot)for(auto& evaluator:bot->evaluators)evaluator->audit_order=audit;")
    left = code.index("                auto started=now();")
    right = code.index("                if(audit && target){", left)
    code = code[:left] + (HERE / "turn.inc").read_text() + code[right:]
    code = replace(code, "                if(audit && target){", """                if(audit && target){
                    m.text("secondUciReceipt",std::to_string(bot->evaluators.back()->order_receipt));""")
    code = replace(code, 'const bool overlap=role==', 'bool overlap=role==')
    code = replace(code, 'struct EarlyResult {', '#ifdef FOW_DEADLINE_FIXTURE\n#include "snapshot.hpp"\n#endif\nstruct EarlyResult {')
    code = replace(code, '            size_t seq,count;', """#ifdef FOW_DEADLINE_FIXTURE
            if(line.rfind("LABSNAP ",0)==0){lab::snapshot(line.substr(8),bot.get(),fallback,empty);continue;}
            if(line=="LABENABLE" || line=="LABDISABLE"){
                overlap=line=="LABENABLE";std::cout<<"{}"<<std::endl;continue;
            }
#endif
            size_t seq,count;""")
    shutil.copyfile(HERE.parent / "v6_live_forks" / "snapshot.hpp", src / "snapshot.hpp")
    path.write_text(code)
    for lab in ([False, True] if fixture else [False]):
        flags = ["-DFOW_DEADLINE_FIXTURE"] if lab else []
        exe = out / ("deadline-brain" if lab else "brain")
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", *flags, path, "-o", exe], check=True)
    return out / "brain"
