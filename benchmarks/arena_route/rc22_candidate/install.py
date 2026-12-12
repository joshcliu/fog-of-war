"""Install RC22 on a clean frozen RC12c copy. Paid work is disabled by default."""
import importlib.util
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError(f"Unexpected frozen scaffold at {old!r}")
    return source.replace(old, new)


def install(package):
    base = HERE.parent / "rc21_candidate" / "install.py"
    spec = importlib.util.spec_from_file_location("frozen_rc21", base)
    rc21 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc21)
    rc21.install(package)
    native = Path(package) / "native"
    shutil.copyfile(HERE / "leverage.inc", native / "leverage.inc")
    path = native / "search.hpp"
    path.write_text(once(path.read_text(), '#include "client.hpp"', '#include <tuple>\n#include "client.hpp"'))

    path = native / "paired_work.inc"
    s = path.read_text()
    s = once(s, "uint64_t engine_queries() const", '#include "leverage.inc"\n\nuint64_t engine_queries() const')
    s = once(s, "const std::string& origin, double end, std::string& choice)", "const std::string& origin, const std::string& stock_move, double end, std::string& choice)")
    s = once(s, "    choice=preferred;", """    const auto leaders=utility_leaders();
    if(leaders.second>=actual->actions.size() || uci(actual->actions[leaders.first])!=preferred ||
       uci(actual->actions[leaders.second])!=alternative)
        throw std::logic_error("RC22 proposal is not the stock final utility pair");
    const double before_a=actual->utilities[leaders.first], before_b=actual->utilities[leaders.second];
    const double gap=std::abs(before_a-before_b);
    out.set("moveAValueBefore",before_a);out.set("moveBValueBefore",before_b);
    out.set("utilityGap",gap);out.text("stockMove",stock_move);
    out.set("policyABefore",actual->rm.strategy[leaders.first]);out.set("policyBBefore",actual->rm.strategy[leaders.second]);
    out.flag("directEligible",false);out.flag("directUsed",false);
    out.set("ownUpdatesBefore",actual->rm.updates);
    choice=stock_move;""")
    s = once(s, '        out.flag("complete",reason=="complete");', '''        out.set("moveAValueAfter",actual->utilities[leaders.first]);out.set("moveBValueAfter",actual->utilities[leaders.second]);
        out.set("ownUpdatesAfter",actual->rm.updates);
        out.set("policyAAfter",actual->rm.strategy[leaders.first]);out.set("policyBAfter",actual->rm.strategy[leaders.second]);
        out.flag("complete",reason=="complete");''')
    start = s.index("        RNG proposals(seed);")
    end = s.index("        const auto deep=", start)
    s = s[:start] + """        const auto chosen=leverage_pick(catalog,end);
        const auto& r=catalog[chosen.row];
        const auto j=r.replies[chosen.slot];
        const bool use_directed=leverage_qualifies(chosen.bound,gap);
        out.flag("directEligible",use_directed);
        out.set("actualTotalReach",chosen.total_reach);out.set("groupReach",groups[r.group].reach);
        out.set("withinGroupChance",groups[r.group].chance[r.slot]);
        out.set("rootSolverWeight",chosen.weight);out.set("rawReplyProbability",chosen.reply_mass);
        out.set("headroom",chosen.headroom);out.set("leverage",chosen.bound);
        out.set("shallowValue",chosen.shallow_value);out.flag("shallowParentProxy",chosen.parent_proxy);
        out.text("shallowAction",chosen.shallow_leads?preferred:alternative);
        out.set("pairsScored",chosen.scored);
""" + s[end:]
    s = once(s, '''        out.set("rootProbability",r.mass/std::accumulate(masses.begin(),masses.end(),0.));
        out.set("replyProbability",weights[slot]);out.set("possibleRoots",catalog.size());''',
             '''        out.set("possibleRoots",catalog.size());''')
    s = once(s, '''        if(mode=="paired") {''', '''        if(mode=="paired" && use_directed) {
            out.flag("directUsed",true);''')
    path.write_text(s)

    path = native / "brain.cpp"
    s = once(path.read_text(), '"FOW_RC21_MODE"', '"FOW_RC22_MODE"')
    s = once(s, '"FOW_RC21_AUDIT"', '"FOW_RC22_AUDIT"')
    s = once(s, "        std::string rc21_choice,rc21_alt,rc21_origin;", "        std::string rc21_choice,rc22_leader,rc21_alt,rc21_origin;")
    s = once(s, "arm,rc21_choice,rc21_alt,seed,rc21_origin,end,selected", "arm,rc22_leader,rc21_alt,seed,rc21_origin,rc21_choice,end,selected")
    s = once(s, '            if(receipt.fields.at("complete")=="true" && king_scanned)', '''            receipt.text("solverMove",selected);
            if(receipt.fields.at("complete")=="true" && king_scanned)''')
    s = once(s, "rc21_choice.clear();rc21_alt.clear();", "rc21_choice.clear();rc22_leader.clear();rc21_alt.clear();")
    s = once(s, "audit.inspect(search.groups, search.actual, search.me, choice);", """const auto leaders=search.utility_leaders();
                    rc22_leader=uci(search.actual->actions.at(leaders.first));
                    audit.inspect(search.groups, search.actual, search.me, rc22_leader);""")
    s = once(s, '"/"+choice+"/"+audit.alternative', '"/"+choice+"/"+rc22_leader+"/"+audit.alternative')
    s = once(s, '                    m.fields["rc21"]=receipt.json();', '                    m.fields["rc22"]=receipt.json();')
    path.write_text(s)


if __name__ == "__main__":
    install(sys.argv[1])
