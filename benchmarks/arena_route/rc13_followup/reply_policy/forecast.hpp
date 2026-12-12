// Postdecision measurement. Only the hypothetical defender's visible board enters its prediction.
namespace rc13_reply {
using namespace obscuro;
using Dist = std::map<std::string,double>;

inline Vec table_policy(const State& s,const std::vector<Move>& menu,const policy::Table& table) {
    const U seen=visible(s,s.turn);
    State v=s;
    for (U& pieces:v.pieces) pieces&=seen;
    v.colors[!s.turn]&=seen;
    v.promoted&=seen;
    v.rights&=v.colors[s.turn];
    if (v.ep>=0 && !(seen&bit(v.ep))) v.ep=-1;
    policy::Context context(v,-1);
    Vec p;
    for (Move m:menu) {
        int x[policy::SLOTS];
        policy::features(v,context,m,x);
        p.push_back(table.score(x));
    }
    double top=*std::max_element(p.begin(),p.end()), total=0.;
    for (double& x:p) {x=std::exp(x-top); total+=x;}
    for (double& x:p) x=.9*x/total+.1/p.size();
    return p;
}

inline Metrics read(Agent& agent,const std::string& played,const policy::Table& table) {
    auto& search=*agent.search;
    if (!table.ready() || !search.actual || search.actual->identity!=Identity{search.me,agent.history})
        throw std::runtime_error("Unavailable reply context");
    const auto& menu=search.actual->actions;
    size_t a=0;
    while (a<menu.size() && uci(menu[a])!=played) ++a;
    if (a==menu.size()) throw std::runtime_error("Archived own action absent");
    std::array<Dist,5> out; // solved/prior, uniform/prior, table/prior, solved/reach, legal/prior
    double mass=0., reach_total=0., solved=0.;
    size_t paths=0;
    std::map<Hist,Vec> predicted;
    for (const Group& g:search.groups) for (size_t k=0;k<g.roots.size();++k) {
        const auto& root=g.roots[k].node;
        if (root->info!=search.actual) continue;
        const double w=g.prior*g.chance.at(k), reach=g.reach*g.chance.at(k);
        if (w<=0 && reach<=0) continue;
        auto node=root->children.at(a);
        ++paths;
        mass+=w;
        reach_total+=reach;
        if (node->terminal) {
            for (size_t i=0;i<5;++i) out[i]["END"]+=i==3?reach:w;
            continue;
        }
        const auto replies=actions(node->board);
        if (replies.empty()) throw std::runtime_error("Missing nonterminal legal menu");
        auto h=node->histories[!search.me];
        auto it=search.infos.find({!search.me,h});
        auto info=it==search.infos.end()?nullptr:it->second;
        if (info && (info->actions.size()!=replies.size() || info->identity!=Identity{!search.me,h}))
            throw std::runtime_error("Mismatched reply information set");
        if (info) solved+=w;
        Vec p=table_policy(node->board,replies,table);
        auto pair=predicted.emplace(h,p);
        if (!pair.second && pair.first->second!=p)
            throw std::runtime_error("Reply distribution varies within one information set");
        const double uniform=1./replies.size();
        for (size_t b=0;b<replies.size();++b) {
            std::string move=uci(replies[b]);
            if (info && uci(info->actions[b])!=move) throw std::runtime_error("Mismatched menu order");
            double q=info?info->rm.strategy.at(b):uniform;
            out[0][move]+=w*q;
            out[1][move]+=w*uniform;
            out[2][move]+=w*p[b];
            out[3][move]+=reach*q;
            out[4][move]+=w;
        }
    }
    Metrics m;
    m.set("paths",paths);m.set("priorMass",mass);m.set("reachMass",reach_total);
    if (!paths || mass<=0.) return m;
    m.set("solvedMass",solved/mass);
    const char* names[]={"native","uniform","table","reach","legal"};
    for (size_t i=0;i<5;++i) {
        double denominator=i==3?reach_total:mass;
        if (denominator<=0.) continue;
        Metrics row;double total=0.;
        for (const auto& [name,w]:out[i]) {
            row.set(name,w/denominator);total+=w/denominator;
        }
        if (i!=4 && std::abs(total-1.)>1e-6) throw std::runtime_error("Unnormalized reply policy");
        m.fields[names[i]]=row.json();
    }
    return m;
}
}
