// Inside Search. All probabilities and values below come from the completed
// ordinary private search. On-path root weights use the same relative reaches
// as the own CFR pass, including worlds with no audited history or mismatch.
static constexpr double leverage_epsilon = 1e-12;

std::pair<size_t,size_t> utility_leaders() const {
    if(!actual || actual->actions.empty() || actual->utilities.size()!=actual->actions.size())
        throw std::logic_error("RC22 missing root utilities");
    const size_t n=actual->actions.size();
    size_t first=n, second=n;
    for(size_t i=0;i<n;++i){
        const double v=actual->utilities[i];
        if(!std::isfinite(v)) throw std::logic_error("RC22 nonfinite root utility");
        // Stock legal actions are sorted by UCI. Keep the earlier action on
        // exact ties, and never perturb the stored strategy or its ordering.
        if(first==n || v>actual->utilities[first]) {second=first;first=i;}
        else if(second==n || v>actual->utilities[second]) second=i;
    }
    return {first,second};
}

struct LeveragePick {
    size_t row=0, slot=0, scored=0;
    double total_reach=0., weight=0., reply_mass=0., shallow_value=0., headroom=0., bound=0.;
    bool parent_proxy=false, shallow_leads=false;
};

double actual_solver_mass(double deadline) const {
    double total=0.;
    for(const auto& group:groups){
        check_time(deadline);
        for(size_t i=0;i<group.roots.size();++i) {
            if(group.roots[i].node->histories[me]==actual->identity.second)
                total+=group.reach*group.chance.at(i);
        }
    }
    if(!std::isfinite(total) || total<0.) throw std::logic_error("RC22 invalid total reach");
    return total;
}

static bool leverage_qualifies(double bound, double gap) {
    return bound>leverage_epsilon && bound+leverage_epsilon >= gap;
}

LeveragePick leverage_pick(const std::vector<WorkRoot>& catalog, double deadline) const {
    if(catalog.empty()) throw std::logic_error("RC22 empty leverage catalog");
    const double total=actual_solver_mass(deadline);
    LeveragePick best;
    std::string best_reply,best_fen;
    Hist best_opp=0;
    bool have=false;
    size_t scored=0;
    for(size_t row=0;row<catalog.size();++row){
        check_time(deadline);
        const auto& r=catalog[row];
        const auto& g=groups.at(r.group);
        const double w=total>0. ? g.reach*g.chance.at(r.slot)/total : 0.;
        const std::string fen=to_fen(r.root->board);
        const auto opp=r.root->histories[!me];
        for(size_t s=0;s<r.replies.size();++s){
            const auto j=r.replies[s];
            const bool a_shallow=!rc21::resolved(rc21::coverage(*r.a,j));
            const auto& shallow=a_shallow?r.a:r.b;
            const auto& deep=a_shallow?r.b:r.a;
            const auto q=r.likelihood[s];  // unconditioned shared opponent PRM probability
            const bool proxy=shallow->children.empty();
            // An unopened parent is valued as one scalar regardless of reply.
            // Attribute that scalar to every possible reply as the baseline,
            // flagging that the individual reply has never been statically valued.
            double v=proxy?shallow->value:shallow->children.at(j)->value;
            if(!std::isfinite(v)||std::abs(v)>1.+leverage_epsilon||
               !std::isfinite(w)||w<0.||w>1.+leverage_epsilon||
               !std::isfinite(q)||q<0.||q>1.+leverage_epsilon)
                throw std::logic_error("RC22 invalid leaf value, weight or reply probability");
            v=std::clamp(v,-1.,1.);
            // r.a is the utility leader, including lexical tie breaking. Its
            // continuation can move down by v-(-1); r.b can move up by 1-v.
            const double headroom=a_shallow?1.+v:1.-v;
            const double joint=w*q, bound=joint*headroom;
            const auto reply=uci(deep->info->actions.at(j));
            const double prior_joint=best.weight*best.reply_mass;
            bool better=!have || bound>best.bound;
            if(have && bound==best.bound){
                if(joint!=prior_joint) better=joint>prior_joint;
                else if(proxy!=best.parent_proxy) better=!proxy;
                else better=std::tie(reply,fen,opp,r.group,r.slot) <
                            std::tie(best_reply,best_fen,best_opp,catalog[best.row].group,catalog[best.row].slot);
            }
            if(better){
                have=true;best={row,s,0,total,w,q,v,headroom,bound,proxy,a_shallow};
                best_reply=reply;best_fen=fen;best_opp=opp;
            }
            ++scored;
        }
    }
    if(!have) throw std::logic_error("RC22 candidate with no actionable reply");
    best.scored=scored;
    return best;
}
