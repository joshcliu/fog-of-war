// A portable snapshot of the finite game used by Search::iteration(). Expansion
// and belief updates are intentionally outside this laboratory representation.
#pragma once

namespace frontier {
using namespace obscuro;

struct Complete : std::exception {};

inline void write_prm(std::ostream& out, const PRM& rm) {
    out << rm.updates << ' ';
    for(const Vec* v : {&rm.q, &rm.pred, &rm.strategy})
        for(double x : *v) out << x << ' ';
    out << '\n';
}

inline void read_prm(std::istream& in, PRM& rm) {
    in >> rm.updates;
    for(Vec* v : {&rm.q, &rm.pred, &rm.strategy})
        for(double& x : *v) in >> x;
}

inline void dump(Search& s, const std::string& path) {
    std::ofstream out(path);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out << std::setprecision(17);
    std::vector<NodePtr> nodes;
    std::unordered_map<Node*,size_t> node_id;
    std::vector<std::shared_ptr<Info>> infos;
    std::unordered_map<Info*,size_t> info_id;
    std::function<void(const NodePtr&)> collect = [&](const NodePtr& n) {
        if(!node_id.emplace(n.get(),nodes.size()).second) return;
        nodes.push_back(n);
        if(n->children.empty()) return;
        if(info_id.emplace(n->info.get(),infos.size()).second) infos.push_back(n->info);
        for(const auto& child : n->children) collect(child);
    };
    for(const auto& group : s.groups) for(const auto& root : group.roots) collect(root.node);
    out << "RC1FRONTIER1 " << s.me << ' ' << infos.size() << ' ' << nodes.size() << ' '
        << s.groups.size() << ' ' << info_id.at(s.actual.get()) << ' ' << s.pmax << '\n';
    for(const auto& info : infos) {
        out << info->player << ' ' << info->actions.size() << ' ';
        for(Move a : info->actions) out << uci(a) << ' ';
        write_prm(out,info->rm);
    }
    for(const auto& n : nodes) {
        out << n->value << ' ' << n->children.size();
        if(!n->children.empty()) {
            out << ' ' << info_id.at(n->info.get());
            for(const auto& child : n->children) out << ' ' << node_id.at(child.get());
        }
        out << '\n';
    }
    for(const auto& g : s.groups) {
        out << g.alt << ' ' << g.prior << ' ' << g.reach << ' ' << g.roots.size() << ' ';
        for(size_t i=0;i<g.roots.size();++i) out << node_id.at(g.roots[i].node.get()) << ' ' << g.chance[i] << ' ';
        write_prm(out,g.enter);
    }
    write_prm(out,s.selector->rm);
    out.close();
}

inline void restore(Search& s, const std::string& path, bool cold) {
    std::ifstream in(path);
    in.exceptions(std::ios::badbit | std::ios::failbit);
    std::string version;
    size_t n_infos,n_nodes,n_groups,actual;
    in >> version >> s.me >> n_infos >> n_nodes >> n_groups >> actual >> s.pmax;
    if(version!="RC1FRONTIER1" || !n_infos || !n_groups) throw std::runtime_error("bad finite game header");
    std::vector<std::shared_ptr<Info>> infos;
    for(size_t i=0;i<n_infos;++i) {
        bool player;size_t count;
        in >> player >> count;
        std::vector<Move> actions;
        for(size_t j=0;j<count;++j) { std::string a;in >> a;actions.push_back(parse_move(a)); }
        auto info=std::make_shared<Info>(Identity{player,i},actions);
        read_prm(in,info->rm);
        if(cold) {
            std::fill(info->rm.q.begin(),info->rm.q.end(),0.);
            std::fill(info->rm.pred.begin(),info->rm.pred.end(),0.);
        }
        infos.push_back(info);
    }
    s.actual=infos.at(actual);
    std::vector<NodePtr> nodes(n_nodes);
    for(auto& n : nodes) n=std::make_shared<Node>();
    for(auto& n : nodes) {
        size_t count;in >> n->value >> count;
        if(count) {
            size_t id;in >> id;n->info=infos.at(id);
            if(count!=n->info->actions.size()) throw std::runtime_error("action mismatch");
            for(size_t j=0;j<count;++j) { size_t child;in >> child;n->children.push_back(nodes.at(child)); }
        }
    }
    s.groups.resize(n_groups);
    for(auto& g : s.groups) {
        size_t count;in >> g.alt >> g.prior >> g.reach >> count;
        for(size_t j=0;j<count;++j) {
            size_t id;double weight;in >> id >> weight;
            g.roots.emplace_back(nodes.at(id));g.chance.push_back(weight);
        }
        read_prm(in,g.enter);
    }
    s.selector=std::make_shared<Info>(Identity{!s.me,0},std::vector<Move>(n_groups));
    read_prm(in,s.selector->rm);
    in.exceptions(std::ios::badbit);
    std::string trailing;
    if(in >> trailing) throw std::runtime_error("trailing finite game data");
}

inline void trace(Search& s,const std::string& path) {
    std::ofstream out(path);out.exceptions(std::ios::badbit | std::ios::failbit);
    s.hard_deadline=infinity;
    // Stability is measured over the second half of each stated solve budget.
    std::vector<std::vector<bool>> stable;
    const std::vector<int> budgets{1,16,64,256};
    for(int b : budgets) { (void)b; stable.emplace_back(s.actual->actions.size(),true); }
    for(int t=1;t<=budgets.back();++t) {
        s.iteration();
        for(size_t k=0;k<budgets.size();++k) {
            int budget=budgets[k];
            if(t*2>=budget && t<=budget)
                for(size_t j=0;j<stable[k].size();++j) stable[k][j]=stable[k][j]&&s.actual->rm.strategy[j]>0.;
            if(t!=budget) continue;
            Vec weights,values;
            for(auto& g:s.groups) for(size_t i=0;i<g.roots.size();++i) {
                auto& n=g.roots[i].node;
                if(n->info!=s.actual) continue;
                weights.push_back(g.reach*g.chance[i]);values.push_back(value(n));
            }
            Vec played=purified(s.actual->rm.strategy,stable[k],s.pmax==0.);
            out << std::setprecision(17) << t << ' ' << s.pmax << ' ' << dot(normalized(weights),values);
            for(size_t j=0;j<played.size();++j)
                out << ' ' << uci(s.actual->actions[j]) << ' ' << s.actual->rm.strategy[j] << ' ' << played[j];
            out << '\n';
        }
    }
}
} // namespace frontier
