"""Construct a release-derived filter with independent native, compiled and inverse modes."""
from pathlib import Path
import subprocess

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_compiled_view.study import ROOT, sha, release_belief
from benchmarks.greek_gift_model.prepare_defense import read


HERE = Path(__file__).resolve().parent


def instrument(cpp):
    original = cpp.read_text()
    begin = original.index('int fb_observe(')
    end = original.index('int fb_move(',begin)
    update = original[begin:end]
    def variant(name, inverse=False):
        body = replace(update, 'int fb_observe(', 'static int '+name+'(')
        body = replace(body,'Evidence evidence(', ('InverseObservation' if inverse else 'CompiledView')+' evidence(')
        body = replace(body, 'child.halfmove>=100 || (check&&!survived(child,mover)) || !evidence.matches(child)',
                       '!evidence.accepts(child,check,mover)')
        if not inverse:
            return body
        start = body.index('        auto add=')
        finish = body.index('            if(!evidence.accepts',start)
        body = body[:start] + '''        auto account = [&]() {
            if ((++pool.generated & 4095) == 0 && seconds>0 &&
                std::chrono::duration<double>(Clock::now()-start).count()>seconds)
                throw std::runtime_error("deadline");
        };
        auto add=[&](const State& child,bool check,bool mover) {
''' + body[finish:]
        old = '''            if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});
            else add(s,pool.pending,pool.side);'''
        new = '''            if(enemy) {
                const U wrong=evidence.disagreements(s);
                moves(s,s.turn,[&](Move m) {
                    account();
                    if (!evidence.permits(s,m,wrong)) { ++inverse_skipped; return; }
                    add(apply(s,m),true,!pool.side);
                });
            } else {
                account();
                add(s,pool.pending,pool.side);
            }'''
        return replace(body,old,new)
    headers = (ROOT/'benchmarks/v7_compiled_view/compiled_view.hpp').read_text() + '\n' + (HERE/'inverse.hpp').read_text()
    dispatch = '''
    inverse_skipped=0;
    const char* mode=std::getenv("FOGITOS_INVERSE_UPDATE");
    if (mode && std::strcmp(mode,"inverse")==0) return inverse_observe(p,view,seconds);
    if (mode && std::strcmp(mode,"compiled")==0) return prior_compiled_observe(p,view,seconds);
'''
    updated = original[:begin] + variant('prior_compiled_observe') + variant('inverse_observe',True) + update.replace('{','{'+dispatch,1) + original[end:]
    cpp.write_text('#include <cstdlib>\n'+replace(updated,'extern "C" {',headers+'\nstatic thread_local uint64_t inverse_skipped=0;\nextern "C" {'))


def build(out):
    plan = read(ROOT/'benchmarks/v7_compiled_view/protocol.json')
    cpp = out/'belief.cpp'
    cpp.write_bytes(release_belief(plan))
    assert sha(cpp) == plan['beliefSha256']
    instrument(cpp)
    source = (ROOT/'benchmarks/v6_belief_parallel/probe.cpp').read_text()
    source = replace(source,'(parallel?parallel_observe:fb_observe)','fb_observe')
    source = replace(source,'    if(argc!=4) return 2;', '''    if(argc==2 && std::string(argv[1])=="contract") return inverse_contract();
    if(argc!=4) return 2;''')
    source = replace(source,"<<pool.generated<<'\\n';","<<pool.generated<<' '<<(own?0:inverse_skipped)<<'\\n';")
    driver = out/'driver.cpp'
    driver.write_text('#include "belief.cpp"\n'+(HERE/'contract.inc').read_text()+'\n'+source)
    subprocess.run(['c++','-std=c++17','-O3','-Werror=return-type',driver,'-o',out/'probe'],check=True)
