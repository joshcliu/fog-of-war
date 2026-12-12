"""Use the remainder of a short preparation queue for solving the retained tree."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_opening_reply_carry import build as native
from benchmarks.v8_opening_reply_carry import study_v2 as fixed

generate_parent=native.generate


def generate(plan,dest):
    generate_parent(plan,dest)
    header=dest/"search.hpp"
    start='prepared_roots.clear(); already_expanded.clear(); prepared_move.clear();'
    header.write_text(native.replace(header.read_text(),start,start+'''
                // A small opening can finish every immediate continuation quickly.
                // Preserve the committed move and use the remaining grant on the
                // live tree, including the newly prepared nodes.
                const double restart=now();
                size_t passes=0;
                while(now()<window_end){
                    try {
                        iteration();
                        ++passes;
                        if(now()<window_end)expand_once(*evaluators.front(),rng);
                        if(now()<window_end)expand_once(*evaluators.back(),rng);
                    } catch(const Deadline&) {break;}
                }
                m.set("returnedPreparationSeconds",now()-restart);
                m.set("returnedPreparationPasses",passes);'''))


if __name__=="__main__":
    with patch.object(native,"generate",generate):
        fixed.main()
