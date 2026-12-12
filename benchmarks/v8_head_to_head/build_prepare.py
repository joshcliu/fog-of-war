"""Research-only fork hooks for the three pinned opponents and submitted v7."""
import inspect
import shutil
import subprocess
from pathlib import Path

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import scheduled_forks as scheduled
from benchmarks.v8_head_to_head import foreign, study

HERE = Path(__file__).resolve().parent
ROOT = study.ROOT


def build(p, out):
    dest = out / "native"
    dest.mkdir()
    scheduled.build(p, dest)
    (dest / "brain").rename(dest / "ordinary")
    src = dest / "sources"
    search = src / "search.hpp"
    text = replace(search.read_text(), "    bool me;", "    bool me;\n" + (HERE / "prepare.inc").read_text())
    # The frozen solver has a 10% settlement allowance after the main loop.
    text = replace(text, "double loop_end=", "if(!rounds)seconds+=ordinary_grant/1.1;\n        double loop_end=")
    text = replace(text, 'Metrics m;m.text("implementation","cpp");',
                   'Metrics m;if(follow_turn)inspect_preparation(history,m);m.text("implementation","cpp");')
    search.write_text(text)
    brain = src / "brain.cpp"
    text = replace(brain.read_text(), "int next_bonus=0;", "int next_bonus=0, horizon=0; double credit=0.;")
    text = replace(text, '            if(line.rfind("LABDOSE ",0)==0){', '''
            if(line.rfind("PREPARE ",0)==0){
                int depth;std::string sealed;std::istringstream cmd(line.substr(8));cmd>>depth>>sealed;
                if(!bot || horizon || empty || !bot->search->actual)throw std::runtime_error("invalid live fork");
                auto &tree=*bot->search;
                auto receipt=tree.prepare_move(parse_move(sealed),bot->history,depth,.5);
                horizon=1;credit=tree.remaining_credit;
                std::cout<<receipt.json()<<std::endl;continue;
            }
            if(line.rfind("LABDOSE ",0)==0){''')
    text = replace(text, "bot->search->fork_bonus=bonus;",
                   """bot->search->follow_turn=horizon;
                        bot->search->ordinary_grant=horizon?(horizon==1?credit*.5:credit):0.;
                        bot->search->fork_bonus=bonus;""")
    text = replace(text, '            m.set("seq",seq);', '''
            if(bot && horizon){
                if(m.fields.count("prepOrdinaryGrant"))credit=std::max(0.,credit-bot->search->ordinary_grant);
                bot->search->ordinary_grant=0.;
                horizon=horizon==1?2:0;bot->search->follow_turn=horizon;
                if(!horizon){credit=0.;bot->search->prepared.clear();}
            }
            m.set("seq",seq);''')
    brain.write_text(text)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",brain,"-o",dest/"brain"],check=True)

    aux = dest / "auxiliary"
    shutil.copytree(ROOT/p["auxiliarySource"], aux)
    snapshot = (ROOT / "benchmarks/v6_live_forks/snapshot.hpp").read_text()
    # Same single-thread check, UCI restart, fork and worker-identity handshake.
    start = snapshot.index("inline void snapshot")
    snap = snapshot[:snapshot.index("inline std::string signature")] + snapshot[start:]
    snap = replace(snap, "Agent* agent,const Fallback& fallback,bool empty", "Agent* agent")
    snap = replace(snap, "quote(signature(agent,fallback,empty))",
                   "quote(std::to_string(agent->history)+\":\"+std::to_string(agent->own_moves)+\":\"+std::to_string(agent->belief.states.size()))")
    (aux/"snapshot.hpp").write_text(snap)
    main = aux / "obscuro.cpp"
    code = replace(main.read_text(), "int main(int argc", '#include "snapshot.hpp"\nint main(int argc')
    code = replace(code, "            size_t used=0;double remaining;",
                   '            if(line.rfind("LABSNAP ",0)==0){lab::snapshot(line.substr(8),&agent);continue;}\n            size_t used=0;double remaining;')
    code = replace(code, 'std::cout<<"move "<<uci(move)<<std::endl;', 'std::cout<<"{\\"move\\":"<<quote(uci(move))<<"}"<<std::endl;')
    main.write_text(code)
    subprocess.run(["c++","-O3","-std=c++17","-pthread",main,"-o",aux/"actor"],check=True)

    app = dest / "misty"
    study.bank.unpack(ROOT/p["mistyArchive"],app,p["remoteHashes"][p["mistyArchive"]])
    adapter = app/"benchmarks/misty_deadline_contract/adapter.py"
    code = replace(adapter.read_text(), "def main():", "import socket\nimport hashlib\n"+inspect.getsource(foreign.clone_misty)+"\n\ndef main():")
    code = replace(code, "                    text=line.strip()", '''                    text=line.strip()
                    if text.startswith("LABSNAP "):
                        if pending:raise RuntimeError("partial input at snapshot")
                        clone_misty(c,text[8:]);continue''')
    code = replace(code, "print('move '+move.uci(),flush=True)", "print(json.dumps(dict(move=move.uci())),flush=True)")
    # Per-branch move logs are captured by the referee. Avoid sharing file offsets.
    code = replace(code, "metrics.write(json.dumps(row)+'\\n');metrics.flush()", "pass")
    compile(code,str(adapter),"exec")
    adapter.write_text(code)
    study.save(out/"build.json", {str(f.relative_to(out)):study.digest(f) for f in
               (dest/"ordinary",dest/"brain",brain,search,aux/"actor",main,aux/"snapshot.hpp",adapter)})
