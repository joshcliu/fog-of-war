"""Add the original opponent-sighting worker to the frozen wide native source."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v7_belief_tail.engine_study import digest, replace_once
from benchmarks.v8_color_width import study as parent

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SIGHT = ROOT / "benchmarks/v7_sighting_games"


def compile_white(source, out):
    dest = out / "sources"
    shutil.copytree(source, dest)
    header = dest / "search.hpp"
    body = replace_once(header.read_text(), "struct PRM {", (SIGHT/"score.hpp").read_text() + "\nstruct PRM {")
    anchor = "    std::pair<Move,Metrics> solve("
    body = replace_once(body, anchor, (SIGHT/"search.inc").read_text() + "\n" + anchor)
    anchor = "        int completed=0;"
    body = replace_once(body, anchor, """        SightingWork sight;
        const char* setting = std::getenv("FOGITOS_WIDE_WHITE_SIGHTING");
        const bool use_sighting = me && setting && std::string(setting) == "1";
""" + anchor)
    body = replace_once(body, "RNG random(seed);bool exploring=me;", "RNG random(seed);bool exploring=me;bool attempted_sighting=false;")
    anchor = "                            auto* counter=admitted>=ordinaryEnd"
    # Keep RC2's opportunity and cap in the first ordinary window. The extra
    # second remains available to both workers and the equilibrium solver.
    body = replace_once(body, anchor, """                            if (use_sighting && worker==0 && !attempted_sighting && admitted>=constructed+.20*seconds) {
                                attempted_sighting=true;
                                const double end=std::min(constructed+.70*seconds,workerEnd);
                                if (admitted+.015<end) investigate_sightings(*engine,random,end,sight);
                                admitted=now();
                                if (admitted>=workerEnd) break;
                            }
""" + anchor)
    anchor = '        m.set("positions",belief.states.size());'
    body = replace_once(body, anchor, """        if (use_sighting) {
            m.set("sightCalls",sight.calls);m.set("sightPairs",sight.pairs);
            m.set("sightMass",sight.coverage);m.set("sightProbes",sight.probes);
            m.set("sightSignals",sight.signals);m.set("sightDifference",sight.difference);
            m.set("sightDirected",sight.directed);m.set("sightSeconds",sight.seconds);
        }
""" + anchor)
    header.write_text(body)
    subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", dest/"brain.cpp", "-o", out/"brain-sighting"], check=True)


def build(plan, out):
    receipt = parent.setup(plan, out)
    compile_white(ROOT/plan["wideSources"], out)
    shutil.copyfile(HERE/"route.sh", out/"sighting-player")
    (out/"sighting-player").chmod(0o755)
    assert digest(out/"sighting-player") == plan["hashes"][str((HERE/"route.sh").relative_to(ROOT))]
    return dict(receipt, white=digest(out/"brain-sighting"), whiteRouter=digest(out/"sighting-player"),
                search=digest(out/"sources/search.hpp"), source=plan["wideSources"])
