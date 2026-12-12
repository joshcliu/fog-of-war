"""Build the clock experiment from a verified copy of the submitted v7 probe."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import prepared_reply_study as previous


def build(out, protocol):
    base = previous.ROOT / "results" / protocol["base"]
    pins = previous.read(base / "build.json")
    release = previous.read(previous.ROOT / "submission/selected/current.json")
    assert release["arenaVersion"] == 7 and previous.hash_file(previous.ROOT / release["archive"]) == pins["archive"]
    assert previous.hash_file(base / "pristine") == pins["pristine"]
    assert previous.hash_file(previous.ENGINE) == pins["stockfish"]
    assert all(previous.hash_file(previous.MODEL / k) == h for k, h in pins["models"].items())
    source = out / "sources"
    shutil.copytree(base / "sources", source)
    assert {f.name: previous.hash_file(f) for f in source.iterdir()} == pins["sources"]
    shutil.copy2(base / "pristine", out / "pristine")
    shutil.copyfile(Path(__file__).with_name("verified_reply.hpp"), source / "verified_reply.hpp")

    prior = source / "prepared_reply.hpp"
    code = replace(prior.read_text(), "const std::vector<std::string>& views)",
                   "const std::vector<std::string>& views, std::string& prepared)")
    prior.write_text(replace(code, '    result.text("priorChoice"', '''
    if (info.rm.updates > 0 && std::count(distribution.begin(), distribution.end(), *top) == 1)
        prepared = uci(info.actions.at(top - distribution.begin()));
    result.text("priorChoice"'''))
    brain = source / "brain.cpp"
    code = replace(brain.read_text(), "        Fallback fallback", '''
        VerifiedReply check;
        const char* setting=std::getenv("FOGITOS_VERIFIED_REPLY");
        if(setting && std::string(setting)=="shadow") check.mode=VerifiedReply::Mode::shadow;
        else if(setting && std::string(setting)=="play") check.mode=VerifiedReply::Mode::play;
        else if(setting && std::string(setting)!="off") throw std::runtime_error("unknown verified reply mode");
        Fallback fallback''')
    code = replace(code, "            Metrics prior;", "            std::string prepared;\n            Metrics prior;")
    code = replace(code, "previous_history,actual,views);", "previous_history,actual,views,prepared);")
    code = replace(code, "                        auto result=bot->search->solve", '''
                        check.begin(seq,bank,views.size()==2 && views[0]==views[1],std::move(prepared));
                        bot->search->reply_check = !rounds && check.mode!=VerifiedReply::Mode::off ? &check : nullptr;
                        auto result=bot->search->solve''')
    brain.write_text(code)

    search = source / "search.hpp"
    code = replace(search.read_text(), "class Search {", '#include "verified_reply.hpp"\nclass Search {')
    code = replace(code, "    bool me;\n    Recall& recall;", "    VerifiedReply* reply_check=nullptr;\n    bool me;\n    Recall& recall;")
    code = replace(code, "        double loop_end=", '''
        if (reply_check) seconds=reply_check->allocate(seconds,deadline-constructed);
        const bool inspect=reply_check && reply_check->turn>=3 && reply_check->turn<=12
            && reply_check->quiet && seconds>=.75;
        bool shortened=false;
        double loop_end=''')
    code = replace(code, "                    completed++;record_support();", '''
                    completed++;record_support();
                    if (inspect && !reply_check->sampled_second) {
                        reply_check->inspect(now()-constructed,actual->rm.strategy,actual->actions);
                        if (reply_check->accepted>=0 && reply_check->mode==VerifiedReply::Mode::play) {
                            shortened=true;
                            stop=true;
                            break;
                        }
                    }''')
    code = replace(code, '        phase="settle";', '''
        if (shortened) {
            double used=std::min(seconds,now()-constructed);
            reply_check->earned=std::max(0.,std::min(1.-reply_check->credit,seconds-used));
            reply_check->credit+=reply_check->earned;
            seconds=used;
        }
        phase="settle";''')
    code = replace(code, "        WeightedRoots weighted;Vec weights;", '''
        if (shortened) {
            choice=static_cast<size_t>(reply_check->accepted);
            std::fill(played.begin(),played.end(),0.);
            played[choice]=1.;
        }
        WeightedRoots weighted;Vec weights;''')
    code = replace(code, '        m.set("recallEntries"', '''
        if (reply_check) {
            m.flag("verifyShortened",shortened);
            m.flag("verifyAccepted",reply_check->accepted>=0);
            m.set("verifyTime",reply_check->checked);
            m.set("verifyEarned",reply_check->earned);
            m.set("verifySpent",reply_check->spent);
            m.set("verifyBalance",reply_check->credit);
            if(reply_check->first>=0)m.text("verifyFirst",uci(actual->actions.at(reply_check->first)));
            if(reply_check->second>=0)m.text("verifySecond",uci(actual->actions.at(reply_check->second)));
        }
        m.set("recallEntries"''')
    search.write_text(code)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(out / "probe")], check=True)
    return dict(archive=pins["archive"], inputs=pins, binary=previous.hash_file(out / "probe"),
                sources={f.name: previous.hash_file(f) for f in source.iterdir()})
