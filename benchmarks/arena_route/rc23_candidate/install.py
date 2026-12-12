"""Install RC23 over the frozen RC12c + RC22 reconstruction, disabled by default."""
import importlib.util
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent


def install(package):
    spec = importlib.util.spec_from_file_location("frozen_rc22", HERE.parent / "rc22_candidate/install.py")
    baseline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baseline)
    baseline.install(package)
    native = Path(package) / "native"
    once = baseline.once
    shutil.copyfile(HERE / "policy_pair.inc", native / "policy_pair.inc")

    path = native / "search.hpp"
    text = path.read_text()
    line = "        Vec played=purified(actual->rm.strategy,stable,pmax==0.);"
    path.write_text(once(text, line, line + "\n        if(rc21_record) rc23_submission_policy=played;"))

    path = native / "leverage.inc"
    text = path.read_text()
    start = text.index("std::pair<size_t,size_t> utility_leaders()")
    end = text.index("struct LeveragePick", start)
    text = text[:start] + '#include "policy_pair.inc"\n\n' + text[end:]
    text = once(text, "bool parent_proxy=false, shallow_leads=false;", "bool parent_proxy=false, shallow_is_stock=false;")
    text = once(text, "leverage_pick(const std::vector<WorkRoot>& catalog, double deadline)",
                "leverage_pick(const std::vector<WorkRoot>& catalog, bool stock_utility_leads, double deadline)")
    start = text.index("            // r.a is the utility leader")
    end = text.index("            const double joint=", start)
    text = text[:start] + """            // A is the stock action, B its policy rival. For either ordering,
            // seek a downward correction to the utility leader or an upward
            // correction to the other action. An exact utility tie gives A precedence.
            const bool shallow_is_utility_leader=a_shallow==stock_utility_leads;
            const double headroom=shallow_is_utility_leader?1.+v:1.-v;
""" + text[end:]
    path.write_text(text)

    path = native / "paired_work.inc"
    text = path.read_text()
    start = text.index("    const auto leaders=utility_leaders();")
    end = text.index("    const double gap=", start)
    text = text[:start] + """    const auto contenders=policy_pair(stock_move);
    const size_t a=contenders.stock, b=contenders.rival;
    if(b>=actual->actions.size() || stock_move!=preferred || uci(actual->actions[b])!=alternative)
        throw std::logic_error("RC23 work pair differs from frozen policy pair");
    const double before_a=actual->utilities[a], before_b=actual->utilities[b];
    const bool stock_leads=before_a>=before_b;
    out.flag("stockUtilityLeads",stock_leads);out.flag("policyTieUsedRaw",contenders.tie_used_raw);
    out.set("purifiedABefore",rc23_submission_policy[a]);out.set("purifiedBBefore",rc23_submission_policy[b]);
    out.set("purifiedGap",rc23_submission_policy[a]-rc23_submission_policy[b]);
    out.set("rawPolicyGap",actual->rm.strategy[a]-actual->rm.strategy[b]);
""" + text[end:]
    text = text.replace("leaders.first", "a").replace("leaders.second", "b")
    text = once(text, "leverage_pick(catalog,end)", "leverage_pick(catalog,stock_leads,end)")
    text = once(text, "chosen.shallow_leads?preferred:alternative", "chosen.shallow_is_stock?preferred:alternative")
    line = "        const Vec play=purified(actual->rm.strategy,stable,pmax==0.);"
    path.write_text(once(text, line, line + '\n        out.set("purifiedAAfter",play[a]);out.set("purifiedBAfter",play[b]);'))

    # Take the exact pair from the search and use it in both the read-only
    # opportunity audit and paid work, even for a nonmodal stock submission.
    path = native / "paired_audit.inc"
    text = path.read_text()
    start = text.index("                 bool me, const std::string& played) {")
    end = text.index("        for (const auto& g : groups)", start)
    text = text[:start] + """                 bool me, size_t p, size_t a) {
        searched=true;
        if(!own || own->player!=me || p>=own->actions.size() || a>own->actions.size() || p==a)
            throw std::logic_error("RC23 invalid survey pair");
        const size_t n=own->actions.size();
        preferred=uci(own->actions[p]);
        if(a<n) alternative=uci(own->actions[a]);
""" + text[end:]
    path.write_text(text)

    path = native / "brain.cpp"
    text = path.read_text().replace("FOW_RC22_MODE", "FOW_RC23_MODE").replace("FOW_RC22_AUDIT", "FOW_RC23_AUDIT")
    text = once(text, 'm.fields["rc22"]=receipt.json();', 'm.fields["rc23"]=receipt.json();')
    text = once(text, "std::string rc21_choice,rc22_leader,rc21_alt,rc21_origin;", "std::string rc21_choice,rc21_alt,rc21_origin;")
    text = once(text, "rc21_choice.clear();rc22_leader.clear();", "rc21_choice.clear();")
    text = once(text, "arm,rc22_leader,rc21_alt,", "arm,rc21_choice,rc21_alt,")
    text = once(text, 'choice+"/"+rc22_leader+"/"+audit.alternative', 'choice+"/"+audit.alternative')
    start = text.index("                    const auto leaders=search.utility_leaders();")
    end = text.index("                }", start)
    text = text[:start] + """                    const auto pair=search.policy_pair(choice);
                    m.flag("policyRivalAvailable",pair.rival<search.actual->actions.size());
                    if(paired_audit) {
                        Metrics raw;
                        for(size_t i=0;i<search.actual->actions.size();++i)
                            raw.set(uci(search.actual->actions[i]),search.actual->rm.strategy[i]);
                        m.fields["pairedRawStrategy"]=raw.json();
                    }
                    audit.inspect(search.groups,search.actual,search.me,pair.stock,pair.rival);
""" + text[end:]
    path.write_text(text)


if __name__ == "__main__":
    install(sys.argv[1])
