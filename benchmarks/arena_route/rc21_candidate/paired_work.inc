// Included inside Search, after the ordinary worker and solver definitions.
struct WorkRoot {
    NodePtr root, a, b;
    size_t group, slot;
    double mass;
    std::vector<size_t> replies;
    Vec likelihood;
};

static std::string coverage_pair(const WorkRoot& r, size_t reply) {
    const bool a = rc21::resolved(rc21::coverage(*r.a,reply));
    const bool b = rc21::resolved(rc21::coverage(*r.b,reply));
    return std::string("[") + (a?"true":"false") + "," + (b?"true":"false") + "]";
}

std::vector<WorkRoot> work_catalog(const std::string& preferred, const std::string& alternative, double deadline) const {
    std::vector<WorkRoot> catalog;
    size_t p=actual->actions.size(), q=p;
    for(size_t i=0;i<actual->actions.size();++i) {
        const auto name=uci(actual->actions[i]);
        if(name==preferred) p=i;
        if(name==alternative) q=i;
    }
    if(p==q || p>=actual->actions.size() || q>=actual->actions.size()) return catalog;
    for(size_t g=0;g<groups.size();++g) for(size_t i=0;i<groups[g].roots.size();++i) {
        check_time(deadline);
        auto root=groups[g].roots[i].node;
        const double mass=groups[g].prior * groups[g].chance.at(i);
        if(mass<=0. || root->histories[me]!=actual->identity.second || !rc21::verified_history(*root)) continue;
        if(!root->info || !rc21::same_menu(root->info->actions,actual->actions) ||
           root->children.size()!=actual->actions.size()) throw std::logic_error("RC21 root menu");
        auto a=root->children[p], b=root->children[q];
        if(a->terminal || b->terminal || a->histories[!me]!=b->histories[!me] ||
           observation(a->board,!me)!=observation(b->board,!me)) continue;
        if(a->children.empty() && b->children.empty()) continue;
        const auto menu=a->children.empty()?actions(a->board):a->info->actions;
        if(!rc21::same_menu(menu,b->children.empty()?actions(b->board):b->info->actions)) continue;
        WorkRoot r{root,a,b,g,i,mass,{},{}};
        for(size_t j=0;j<menu.size();++j) {
            const auto ca=rc21::coverage(*a,j), cb=rc21::coverage(*b,j);
            if(rc21::resolved(ca)==rc21::resolved(cb)) continue;
            auto shallow=rc21::resolved(ca)?b:a;
            if(shallow->children.empty() && rc21::terminal_if_opened(*shallow,menu[j])) continue;
            // Same opponent history/menu means published infosets share their strategy.
            // If one node is unopened, use the single actually published policy.
            double sum=0.; unsigned available=0;
            for(auto branch:{a,b}) if(!branch->children.empty()) { sum+=branch->info->rm.strategy.at(j); ++available; }
            r.replies.push_back(j);
            r.likelihood.push_back(sum/available);
        }
        if(!r.replies.empty()) catalog.push_back(std::move(r));
    }
    return catalog;
}

uint64_t engine_queries() const {
    uint64_t result=0;
    for(const auto& e:evaluators) result+=e->calls;
    return result;
}

bool ordinary_work_menu(RNG& stream, double deadline) {
    Vec reaches;
    for(const auto& g:groups) reaches.push_back(g.reach);
    reaches=normalized(std::move(reaches));
    for(size_t attempt=0;attempt<128 && !full;++attempt) {
        check_time(deadline);
        auto target=pick_leaf(stream,step%2==0?me:!me,reaches);
        if(target && expand(target,*evaluators.front())) return true;
    }
    return false;
}

bool rc21_record=false, rc21_live=false;
double rc21_reserved=0., rc21_until=0.;
std::vector<bool> rc21_stable;
std::optional<RNG> rc21_draw;

// A single work unit always counts two entire published menus and eight
// completed two-player iterations. Skipped calls never earn work credit.
Metrics extra_work(const std::string& mode, const std::string& preferred,
                   const std::string& alternative, uint64_t seed,
                   const std::string& origin, double end, std::string& choice) {
    if(mode!="paired" && mode!="independent") throw std::logic_error("unknown RC21 work mode");
    const double start=now(), restore_deadline=hard_deadline;
    const auto initial_nodes=Node::live.load(), initial_evals=engine_queries();
    const auto initial_pubs=expansions, initial_updates=iterations;
    Metrics out;
    out.text("mode",mode);out.set("proposalSeed",seed);out.text("originKey",origin);
    out.flag("attempted",false);
    choice=preferred;
    std::string reason="bank";
    auto finish=[&](){
        hard_deadline=restore_deadline;
        out.flag("complete",reason=="complete");out.text("reason",reason);out.text("move",choice);
        out.set("nodesBefore",initial_nodes);out.set("nodesAfter",Node::live.load());
        out.set("evaluatorCallsBefore",initial_evals);out.set("evaluatorCallsAfter",engine_queries());
        out.set("published",expansions-initial_pubs);out.set("updates",iterations-initial_updates);
        out.set("workMicros",std::llround((now()-start)*1.e6));
        return out;
    };
    hard_deadline=end;
    try {
        auto catalog=work_catalog(preferred,alternative,end);
        if(catalog.empty()) { reason="noWitness"; return finish(); }
        out.flag("attempted",true);
        RNG proposals(seed);
        Vec masses;
        for(const auto& root:catalog) masses.push_back(root.mass);
        const size_t k=draw(masses,proposals);
        const auto& r=catalog[k];
        auto weights=normalized(r.likelihood);
        for(double& x:weights) x=.9*x+.1/weights.size();
        const size_t slot=draw(weights,proposals), j=r.replies[slot];
        const auto deep=rc21::resolved(rc21::coverage(*r.a,j))?r.a:r.b;
        const auto shallow=deep==r.a?r.b:r.a;
        const auto reply=uci(deep->info->actions.at(j));
        Metrics desc;
        const std::string root_key=std::to_string(Recall::digest(to_fen(r.root->board)+"/"+
            std::to_string(r.root->histories[!me])+"/"+std::to_string(r.group)+"/"+std::to_string(r.slot)));
        desc.text("rootKey",root_key);desc.text("moveA",preferred);desc.text("moveB",alternative);desc.text("reply",reply);
        out.fields["proposal"]=desc.json();
        out.text("proposalKey",std::to_string(Recall::digest(origin+desc.json())));
        out.set("rootProbability",r.mass/std::accumulate(masses.begin(),masses.end(),0.));
        out.set("replyProbability",weights[slot]);out.set("possibleRoots",catalog.size());
        out.set("possibleReplies",r.replies.size());out.fields["resolvedBefore"]=coverage_pair(r,j);
        // Re-audit all actionable siblings of this same sampled root, without
        // conditioning the result on a previously supported move being chosen.
        std::string sibling_key=root_key;
        for(auto reply_index:r.replies) sibling_key+="/"+uci(deep->info->actions.at(reply_index));
        Metrics siblings;
        siblings.text("catalogKey",std::to_string(Recall::digest(sibling_key)));
        siblings.set("eligible",r.replies.size());siblings.set("bothBefore",0);
        RNG ordinary(seed ^ UINT64_C(0x38516e0c4ab172e7));
        reason="menuQuota";
        if(mode=="paired") {
            if(shallow->children.empty() && !expand(shallow,*evaluators.front())) return finish();
            const auto child=shallow->children.at(j);
            if(child->terminal || !child->children.empty()) throw std::logic_error("RC21 shallow witness changed");
            if(!expand(child,*evaluators.front())) return finish();
        }
        while(expansions-initial_pubs<2) {
            if(!ordinary_work_menu(ordinary,end)) {reason="noIndependentTarget";return finish();}
        }
        out.fields["resolvedAfter"]=coverage_pair(r,j);
        size_t both=0;
        for(auto reply_index:r.replies) both+=rc21::resolved(rc21::coverage(*r.a,reply_index)) &&
            rc21::resolved(rc21::coverage(*r.b,reply_index));
        siblings.set("bothAfter",both);out.fields["siblings"]=siblings.json();
        reason="iterationQuota";
        auto stable=rc21_stable;
        if(stable.size()!=actual->actions.size() || !rc21_draw) throw std::logic_error("missing RC21 final policy history");
        for(int n=0;n<8;++n) {
            rc21::PassJournal pass;
            iteration<true>(&pass);
            pass.commit();
            for(size_t i=0;i<stable.size();++i) stable[i]=stable[i] && actual->rm.strategy[i]>0;
        }
        // Frozen RC12c uses current-iterate purification, stock RNG on safe
        // mixes, then its ordinary whole-belief king check. The latter runs in
        // brain.cpp with the identical set of boards scanned on the stock pass.
        if(final_rule!=0 || hold_choice) throw std::logic_error("RC21 needs frozen stock final rule");
        auto prng=*rc21_draw;
        const Vec play=purified(actual->rm.strategy,stable,pmax==0.);
        const size_t pick=pmax==0.?draw(play,prng):size_t(std::max_element(play.begin(),play.end())-play.begin());
        Vec king(actual->actions.size());double total=0., saved_value=0.;
        for(auto& g:groups) for(size_t i=0;i<g.roots.size();++i) {
            check_time(end);
            const auto& node=g.roots[i].node;
            if(node->histories[me]!=actual->identity.second) continue;
            const double w=g.reach*g.chance[i];total+=w;
            saved_value+=w*value(node,end);
            policy::KingWatch watch(node->board,me);
            for(size_t a=0;a<king.size();++a) if(policy::king_falls(node->board,watch,actual->actions[a],me)) king[a]+=w;
        }
        if(total>0.) for(auto& v:king) v/=total;
        else {
            // The stock helper normalizes a zero-reach vector to uniform.
            size_t count=0; std::fill(king.begin(),king.end(),0.);saved_value=0.;
            for(auto& g:groups) for(const auto& rt:g.roots) if(rt.node->histories[me]==actual->identity.second) {
                check_time(end);++count;saved_value+=value(rt.node,end);policy::KingWatch watch(rt.node->board,me);
                for(size_t a=0;a<king.size();++a) king[a]+=policy::king_falls(rt.node->board,watch,actual->actions[a],me);
            }
            if(!count) throw std::logic_error("no actual root after RC21");
            total=double(count);for(auto& v:king) v/=total;
        }
        check_time(end);
        root_choice=pick;root_values=actual->utilities;root_king_sample=std::move(king);previous_value=saved_value/total;
        choice=uci(actual->actions[pick]);reason="complete";
    } catch(const Deadline&) {reason="bank";}
    return finish();
}
