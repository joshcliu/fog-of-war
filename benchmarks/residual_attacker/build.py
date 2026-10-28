"""Isolated incumbent adapter: propose, then commit the actually executed move."""
import difflib
import shutil
import subprocess
from pathlib import Path
import run_clock_smoke as checks
from sketch5_parallel import ROOT, LINUX, save, sha


def build(out):
    snapshot = out/'candidate'
    preflight = out/'preflight'
    preflight.mkdir()
    shutil.copytree(LINUX/'incumbent', snapshot)
    patches = []
    def edit(name, replacements):
        path = snapshot/'native'/name
        before = text = path.read_text()
        for old, new in replacements:
            text = checks.replace_once(text, old, new)
        path.write_text(text)
        patches.extend(difflib.unified_diff(before.splitlines(True), text.splitlines(True),
            fromfile='a/native/'+name, tofile='b/native/'+name))
    edit('adaptive.hpp', [
        ('    bool adaptive=false,parallel=true,diagnostics=false;',
         '    bool adaptive=false,parallel=true,diagnostics=false;\n    bool residual_offer=false;')])
    edit('obscuro.cpp', [
        ('            else if(flag=="--seconds")',
         '            else if(flag=="--residual-offer")options.residual_offer=true;\n            else if(flag=="--seconds")'),
        ('        if(!diagnostic.empty())return probe',
         '        if(options.residual_offer&&!options.adaptive)throw std::runtime_error("Residual requires research mode");\n        if(!diagnostic.empty())return probe'),
        ('            Move move=agent.choose(remaining);agent.record_move(move);', '''            Move move=agent.choose(remaining);
            if(options.residual_offer){
                // No additional RNG draws or search are performed by this adapter.
                // Only completed search outputs may be modified. A fallback is locked.
                Metrics offer=agent.last_metrics;offer.text("baseline",uci(move));
                std::vector<Move> allowed{move};std::string rows="[";
                if(offer.fields.at("fallback")=="false"&&agent.search->actual){
                    auto& info=*agent.search->actual;
                    for(size_t i=0;i<info.actions.size();i++){
                        if(i)rows+=",";
                        Metrics r;r.text("move",uci(info.actions[i]));
                        r.set("utility",info.utilities.at(i));r.set("probability",info.rm.strategy.at(i));
                        r.set("visits",info.selected.at(i));rows+=r.json();
                        allowed.push_back(info.actions[i]);
                    }
                }
                offer.fields["rootActions"]=rows+"]";
                std::cout<<"offer "<<offer.json()<<std::endl;
                std::string commit;
                if(!std::getline(std::cin,commit)||commit.rfind("commit ",0)!=0)
                    throw std::runtime_error("Missing residual commit");
                std::string requested=commit.substr(7);bool found=false;Move actual=move;
                for(auto candidate:allowed)if(uci(candidate)==requested){actual=candidate;found=true;break;}
                if(!found)throw std::runtime_error("Residual commit outside offered actions");
                bool changed=uci(actual)!=uci(move);
                agent.last_metrics.text("residualBaseline",uci(move));
                agent.last_metrics.flag("residualOverride",changed);
                if(changed){
                    // Do not reuse a blueprint whose final policy was overridden.
                    // Beliefs, private observations and actual action history survive.
                    agent.reset_search();
                    agent.last_metrics.fields["strategy"]="{"+quote(uci(actual))+":1}";
                    agent.last_metrics.set("mixedActions",1);
                }
                move=actual;
            }
            agent.record_move(move);''')])
    (preflight/'adapter.patch').write_text(''.join(patches))
    checks.DEST = preflight
    checks.CHAMPION = LINUX/'incumbent'
    checks.SNAPSHOT = snapshot
    binary = snapshot/'reference/assets/obscuro'
    command = ['g++','-std=c++17','-O3','-DNDEBUG','-pthread',str(snapshot/'native/obscuro.cpp'),'-o',str(binary)]
    checks.run_checked(command, 'build-adapter')
    checks.run_checked(['g++','-std=c++17','-O2','-pthread','-I',str(snapshot/'native'),
        str(snapshot/'native/tests.cpp'),'-o',str(preflight/'native-tests')], 'build-native-tests')
    checks.run_checked([str(preflight/'native-tests')], 'native-tests')
    parity = checks.compare_fixed('g++')
    manifest = {'command':command, 'binarySha256':sha(binary),
        'compiler':subprocess.check_output(['g++','--version'],text=True).splitlines()[0],
        'sourceSha256':{str(p.relative_to(snapshot)):sha(p) for p in (snapshot/'native').glob('*') if p.suffix in ('.hpp','.cpp')}}
    save(snapshot/'linux-build.json',manifest)
    save(preflight/'default-off-parity.json',parity)
    return snapshot
