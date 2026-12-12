"""Build the optional opening allocator in an isolated copy of submitted v7."""
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_clocks import prepared_reply_study as old


def build(out, plan):
    selection = old.read(old.ROOT / "submission/selected/current.json")
    archive = old.ROOT / selection["archive"]
    assert selection["arenaVersion"] == 7 and old.hash_file(archive) == plan["release"] == selection["sha256"]
    source = out / "sources"
    source.mkdir()
    with ZipFile(archive) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (source / Path(name).name).write_bytes(z.read(name))
        original_player = z.read("player.py")
        assert original_player == Path(old.player.__file__).read_bytes()
        for name in ("0.npz", "1.npz"):
            assert (old.MODEL / name).read_bytes() == z.read("model/" + name)
    baseline = old.ROOT / "results/local-v7-prepared-replies-2026-11-22-v1"
    pins = old.read(baseline / "build.json")
    assert old.hash_file(baseline / "pristine") == pins["pristine"] and pins["archive"] == plan["release"]
    assert old.hash_file(old.ENGINE) == pins["stockfish"]
    shutil.copy2(baseline / "pristine", out / "pristine")
    shutil.copyfile(Path(__file__).with_name("opening_credit.hpp"), source / "opening_credit.hpp")
    search = source / "search.hpp"
    code = replace(search.read_text(), "class Search {", '#include "opening_credit.hpp"\nclass Search {')
    code = replace(code, "    bool me;\n    Recall& recall;", "    OpeningCredits* credits=nullptr;\n    bool me;\n    Recall& recall;")
    code = replace(code, "        double loop_end=", """        const double ordinary_loop=seconds;
        const double credit_headroom=deadline-constructed;
        if(credits)seconds+=credits->allocate(constructed-start,seconds,credit_headroom);
        double loop_end=""")
    code = replace(code, '        m.set("positions",belief.states.size());', '''        if(credits){
            m.set("creditUsed",credits->used);m.flag("creditGranted",credits->granted);
            m.flag("creditWithheld",credits->withheld);m.flag("creditAffordable",credits->affordable);
            m.set("creditPreviousQuiet",credits->previous_quiet);m.set("creditBaseLoop",ordinary_loop);
            m.set("creditHeadroom",credit_headroom);
        }
        m.set("positions",belief.states.size());''')
    search.write_text(code)
    brain = source / "brain.cpp"
    code = replace(brain.read_text(), "        Fallback fallback", '''        OpeningCredits credits;
        const char* setting=std::getenv("FOGITOS_OPENING_CREDIT");
        const std::string credit_mode=setting?setting:"off";
        if(credit_mode!="off" && credit_mode!="scheduled" && credit_mode!="pressure")
            throw std::runtime_error("unknown opening credit mode");
        credits.pressure=credit_mode=="pressure";
        Fallback fallback''')
    code = replace(code, "            timespec stamp{};", '''            if(credit_mode!="off" && (!(in>>credits.previous_quiet) ||
                    credits.previous_quiet<0 || credits.previous_quiet>2))
                throw std::runtime_error("invalid private update history");
            timespec stamp{};''')
    code = replace(code, "                        auto result=bot->search->solve", '''                        credits.turn=seq;credits.bank=bank;credits.belief=elapsed;
                        bot->search->credits=credit_mode!="off" && !prefix && !rounds?&credits:nullptr;
                        auto result=bot->search->solve''')
    brain.write_text(code)
    supervisor = original_player.decode()
    supervisor = replace(supervisor, "    queued=deque();", '''    previous_quiet=0
    credit_mode=os.environ.get("FOGITOS_OPENING_CREDIT","off")
    queued=deque();''')
    supervisor = replace(supervisor, "            if standby:\n                standby.send(packet)", '''            if credit_mode!="off":
                header,rest=packet.split(b'\\n',1)
                packet=header+b' '+str(previous_quiet).encode()+b'\\n'+rest
            if standby:
                standby.send(packet)''')
    supervisor = replace(supervisor, "            actual='-' if prefix or not standby else choice",
                         '''            if credit_mode!="off":
                previous_quiet=min(previous_quiet+1,2) if source=="search" and info.get("beliefSeconds",float("inf"))<=2 else 0
            actual='-' if prefix or not standby else choice''')
    (out / "player.py").write_text(supervisor)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(out / "probe")], check=True)
    return dict(archive=plan["release"], pristine=pins["pristine"], stockfish=pins["stockfish"],
                models=pins["models"], binary=old.hash_file(out / "probe"), player=old.hash_file(out / "player.py"),
                sources={p.name: old.hash_file(p) for p in source.iterdir() if p.is_file()})
