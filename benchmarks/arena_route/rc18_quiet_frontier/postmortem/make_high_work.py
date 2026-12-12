"""Materialize an isolated variant of trace_private.py with matched historical solver counts."""
from pathlib import Path
import sys

def once(text, old, new):
    if text.count(old) != 1: raise ValueError(old)
    return text.replace(old,new)

def build(target):
    original=Path(__file__).parent
    src=(original/"trace_private.py").read_text()
    src=once(src, '    binary = HERE/(arm+"-brain")', '''    # Diagnostic controls apply only when the worker is about to receive the target private turn.
    driver=src/"brain.cpp"
    text=driver.read_text()
    old="int rounds=prefix?4:opt.rounds;"
    assert text.count(old)==1
    driver.write_text(text.replace(old,old+"""
        if (const char* m=std::getenv("FOW_POSTMORTEM_MARKER")) {
            if (std::ifstream(m).good())
                rounds=std::stoi(std::getenv("FOW_POSTMORTEM_TARGET_ROUNDS"));
        }"""))
    source=header.read_text()
    line="expand_once(*evaluators.front(),rng);expand_once(*evaluators.back(),rng);"
    assert source.count(line)==1
    serial="""if (postmortemHighWork) {
        int last = completed * 5200 / rounds;
        int first = (completed-1) * 5200 / rounds;
        for (int j=first; j<last; ++j) {
            expand_once(j%2 ? *evaluators.back() : *evaluators.front(), rng);
            ++postmortemAttempts;
        }
    } else {"""+line+"}"
    source=source.replace(line,serial)
    start_loop="while(completed==0||(rounds?completed<rounds:now()<loop_end)){"
    assert source.count(start_loop)==1
    prefix=source[:source.index(start_loop)]
    method=prefix.rfind("std::pair<Move,Metrics> solve(")
    brace=source.index("{",method)
    assert method>=0 and brace<source.index(start_loop)
    source=source[:brace+1]+"""
        const char* postmortemMarker=std::getenv("FOW_POSTMORTEM_MARKER");
        const bool postmortemHighWork=postmortemMarker && std::ifstream(postmortemMarker).good();
        int postmortemAttempts=0;
    """+source[brace+1:]
    record='m.set("rootExpansions",root_expansions);'
    assert source.count(record)==1
    source=source.replace(record,'if(postmortemHighWork)m.set("postmortemAttempts",postmortemAttempts);'+record)
    header.write_text(source)
    binary = HERE/(arm+"-brain")''')
    # All preceding turns keep the original 256+10 work. Only these two exact archive cases enter.
    src=once(src,'marker, tsv = outdir/', 'os.environ["FOW_POSTMORTEM_TARGET_ROUNDS"]=str({"white":135,"black":389}[case["color"]])\n    marker, tsv = outdir/')
    src=once(src,'"kingValueSearched", "kingRiskSample"', '"kingValueSearched", "kingRiskSample", "postmortemAttempts"')
    src=once(src,'packages=qualified,lanes=groups,rounds=ROUNDS', 'packages=qualified,lanes=groups,targetAttempts=5200,targetRounds={"white":135,"black":389},rounds=ROUNDS')
    src=once(src,'for a,b in zip(arm_results["stock"]["turns"],arm_results["candidate"]["turns"]):',
        '''for arm in arm_results:
                    target=arm_results[arm]["turns"][-1]
                    assert target["postmortemAttempts"]==5200 and target["iterations"]==grading["actual"]["iterations"]
                    assert not any("postmortemAttempts" in item for item in arm_results[arm]["turns"][:-1])
                for a,b in zip(arm_results["stock"]["turns"],arm_results["candidate"]["turns"]):''')
    with (target/"trace_private.py").open("x") as fp: fp.write(src)
    with (target/"tree_trace.inc").open("xb") as fp: fp.write((original/"tree_trace.inc").read_bytes())

if __name__=="__main__":
    build(Path(sys.argv[1]))
