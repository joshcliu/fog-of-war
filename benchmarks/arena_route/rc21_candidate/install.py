"""Install RC21 on a fresh copy of the frozen RC12c package, default off."""
import importlib.util
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent


def install(package):
    audit_file = HERE.parent / "rc21_paired_expansion" / "install.py"
    spec = importlib.util.spec_from_file_location("stock_rc21_audit", audit_file)
    audit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(audit)
    audit.install(package)
    once = audit.replace_once
    native = Path(package) / "native"
    for filename in ("pass_journal.inc", "paired_work.inc"):
        shutil.copyfile(HERE / filename, native / filename)
    path = native / "search.hpp"
    s = path.read_text()
    s = once(s, "inline void cfr_pass(", '#include "pass_journal.inc"\ntemplate<bool track=false>\ninline void cfr_pass(')
    anchor = "bool update=true,double deadline=infinity) {"
    s = once(s, anchor, "bool update=true,double deadline=infinity,rc21::PassJournal* journal=nullptr) {")
    s = once(s, "        node->fresh=false;", "        if constexpr(track) if(node->fresh) journal->fresh.push_back(node.get());\n        node->fresh=false;")
    s = once(s, "auto& info=*entry.info;info.cf_values=entry.utility;", "auto& info=*entry.info; if constexpr(track) journal->save(info); info.cf_values=entry.utility;")
    s = once(s, "    void iteration() {", "    template<bool track=false> void iteration(rc21::PassJournal* journal=nullptr) {")
    for line in ("weighted_roots(true),me,me,true", "weighted_roots(false),!me,me,true"):
        s = once(s, f"cfr_pass({line},hard_deadline);", f"cfr_pass<track>({line},hard_deadline,journal);")
    s = once(s, "    std::pair<Move,Metrics> solve(", '#include "paired_work.inc"\n    std::pair<Move,Metrics> solve(')
    anchor = "        double loop_end=std::min(constructed+seconds,deadline)"
    s = once(s, anchor, """        rc21_reserved=0.;
        if(rc21_live && !rounds) {
            rc21_reserved=std::min(.50,.20*seconds);
            rc21_until=std::min(deadline-.055,constructed+1.10*seconds);
            seconds-=rc21_reserved;
        }
""" + anchor)
    anchor = "        Vec played=purified("
    s = once(s, anchor, "        if(rc21_record){rc21_stable=stable;rc21_draw.emplace(rng);}\n" + anchor)
    path.write_text(s)

    path = native / "brain.cpp"
    s = path.read_text()
    anchor = '        LayerOptions layer;'
    s = once(s, anchor, '''        const char* work_env=std::getenv("FOW_RC21_MODE");
        const std::string work_mode=work_env?work_env:"off";
        if(work_mode!="off" && work_mode!="paired" && work_mode!="independent") throw std::runtime_error("bad FOW_RC21_MODE");
''' + anchor)
    # Extract the stock king check unchanged, so both arms reapply exactly the
    # same rule to the same cached whole-belief scan (including any deadline
    # prefix) after the eight additional complete iterations.
    start = s.index('                    auto risk=[&](size_t a)')
    stop = s.index('                    }catch(const std::exception&){m.flag("kingCheckFailed"', start)
    stock_king = s[start:stop]
    s = s[:start] + '''                    if(track_work){king_cache=whole;king_counts=counts;king_weights=weight_share;king_scanned=scanned;}
                    score_king(m,choice,whole,counts,weight_share,scanned,check_start);
''' + s[stop:]
    s = once(s, '                    const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;\n                    const Vec& sample=bot->search->root_king_sample;size_t scanned=0;', '                    size_t scanned=0;')
    anchor='        std::cout<<"READY"<<std::endl;'
    s = once(s, anchor, '''        const bool track_work=role=="candidate" && (paired_audit || work_mode!="off");
        if(track_work && (deep_depth || unpredict_floor || stealth_moves || layer.enabled || ensemble!=1 || final_rule || hold_choice))
            throw std::logic_error("RC21 requires the frozen RC12c decision rules");
        Vec king_cache,king_counts,king_weights;size_t king_scanned=0;
        std::string rc21_choice,rc21_alt,rc21_origin;
        double rc21_room=0.;
        auto score_king=[&](Metrics& m,std::string& choice,const Vec& whole,const Vec& counts,const Vec& weight_share,
                            size_t scanned,double check_start){
            const auto& actions=bot->search->root_actions;const Vec& value=bot->search->root_values;
            const Vec& sample=bot->search->root_king_sample;
''' + stock_king + '''        };
        auto run_work=[&](const std::string& arm,uint64_t seed,double end){
            std::string selected;
            auto receipt=bot->search->extra_work(arm,rc21_choice,rc21_alt,seed,rc21_origin,end,selected);
            if(receipt.fields.at("complete")=="true" && king_scanned)
                score_king(receipt,selected,king_cache,king_counts,king_weights,king_scanned,now());
            receipt.text("move",selected);
            return std::make_pair(selected,receipt);
        };
''' + anchor)
    anchor="            size_t seq,count;"
    s = once(s, anchor, '''            if(line.rfind("LABWORK ",0)==0) {
                if(!track_work || !paired_audit || work_mode!="off" || rc21_alt.empty() || !bot)
                    throw std::logic_error("LABWORK without a qualified stock search");
                std::istringstream request(line.substr(8));std::string arm,trailing;unsigned menus,updates;uint64_t seed;
                if(!(request>>arm>>menus>>updates>>seed) || request>>trailing || menus!=2 || updates!=8)
                    throw std::logic_error("bad LABWORK quota");
                auto result=run_work(arm,seed,now()+rc21_room);
                std::cout<<result.second.json()<<std::endl;continue;
            }
''' + anchor)
    anchor="            if(actual!=\"-\"){"
    s = once(s, anchor, '''            if(track_work){rc21_choice.clear();rc21_alt.clear();rc21_origin.clear();king_scanned=0;}
''' + anchor)
    anchor = "                        auto result=bot->search->solve"
    s = once(s, anchor, '''                        bot->search->rc21_record=track_work;bot->search->rc21_live=work_mode!="off" && !prefix;
''' + anchor)
    s = once(s, '            if (paired_audit && role == "candidate") {', '            if (track_work) {')
    anchor='                m.set("pairedAuditMicros", (now() - began) * 1.e6);'
    s = once(s, anchor, anchor + '''
                rc21_choice=choice;rc21_alt=audit.mismatches?audit.alternative:"";
                rc21_origin=std::to_string(Recall::digest(transcript+"/"+std::to_string(seq)+"/"+choice+"/"+audit.alternative));
                rc21_room=std::max(0.,deadline-now()-.055);
                if(work_mode!="off") {
                    auto& search=*bot->search;
                    Metrics receipt;receipt.text("mode",work_mode);receipt.flag("attempted",false);receipt.flag("complete",false);
                    receipt.set("published",0);receipt.set("updates",0);receipt.set("workMicros",0);
                    receipt.text("reason",audit.searched?"noWitness":"skipped");
                    double reserve=audit.searched?search.rc21_reserved:0.;
                    const double before=now();
                    if(audit.mismatches) {
                        double until=std::min(search.rc21_until,before+reserve);
                        const uint64_t seed=Recall::digest(rc21_origin+"/"+std::to_string(opt.seed)) & ((uint64_t(1)<<52)-1);
                        auto result=run_work(work_mode,seed,until);
                        if(result.second.fields.at("complete")=="true") choice=result.first;
                        receipt=std::move(result.second);
                    }
                    receipt.set("reservedSeconds",reserve);
                    receipt.set("unusedReserveSeconds",std::max(0.,reserve-(now()-before)));
                    m.fields["rc21"]=receipt.json();
                }''')
    path.write_text(s)


if __name__ == "__main__":
    install(sys.argv[1])
