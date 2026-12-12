// Read after solve() has joined every expansion worker. All values are from the focal seat.
Metrics exchange_audit(Hist history, const std::string& action) const {
    if (!actual || actual->identity != Identity{me,history})
        throw std::runtime_error("wrong root history for exchange audit");
    const auto found = std::find_if(actual->actions.begin(), actual->actions.end(),
        [&](Move m){return uci(m) == action;});
    if (found == actual->actions.end()) throw std::runtime_error("audit move outside the private menu");
    const size_t index = size_t(found - actual->actions.begin());
    using Mass = std::array<double,3>;  // raw root count, group prior, resolving reach
    struct Reply {
        Mass available{}, safe{}, expanded{}, played{}, value_sum{};
    };
    std::map<std::string,Reply> replies;
    Mass total{}, terminal_mass{}, searched{}, playable_capture{};
    for (const auto& group : groups) {
        for (size_t i=0; i<group.roots.size(); ++i) {
            const auto& root = group.roots[i].node;
            if (root->histories[me] != history) continue;
            if (!root->info || root->children.size()!=actual->actions.size() ||
                uci(root->info->actions.at(index))!=action)
                throw std::runtime_error("invalid root action order");
            const Mass weight{1., group.prior * group.chance.at(i), group.reach * group.chance.at(i)};
            const auto& node = root->children.at(index);
            for (size_t k=0;k<3;++k) total[k]+=weight[k];
            if (node->terminal) {
                for (size_t k=0;k<3;++k) terminal_mass[k]+=weight[k];
                continue;
            }
            const auto& board = node->board;
            if (board.turn==me) throw std::runtime_error("wrong simulated reply side");
            const bool expanded = !node->children.empty();
            if (expanded) for (size_t k=0;k<3;++k) searched[k]+=weight[k];
            const auto options = actions(board);
            bool safe_capture = false;
            for (size_t j=0;j<options.size();++j) {
                const Move m=options[j];
                int target=m.to;
                if (board.kind(m.from)==0 && m.to==board.ep && !(bit(m.to)&board.occupied())
                    && m.from%8!=m.to%8)
                    target+=board.turn?-8:8;
                if (target!=found->to || !(board.colors[me]&bit(target))) continue;
                const auto key=uci(m);
                auto& row=replies[key];
                const bool survives=survived(::apply(board,m),board.turn);
                safe_capture |= survives;
                double strategy=0, branch=0;
                if (expanded) {
                    if (uci(node->info->actions.at(j))!=key) throw std::runtime_error("reply order mismatch");
                    strategy=node->info->rm.strategy.at(j);
                    branch=value(node->children.at(j));
                }
                for (size_t k=0;k<3;++k) {
                    row.available[k]+=weight[k];
                    if (survives) row.safe[k]+=weight[k];
                    if (expanded) {
                        row.expanded[k]+=weight[k];
                        row.played[k]+=weight[k]*strategy;
                        row.value_sum[k]+=weight[k]*branch;
                    }
                }
            }
            if(safe_capture) for(size_t k=0;k<3;++k) playable_capture[k]+=weight[k];
        }
    }
    if (!(total[0]>0 && total[1]>0)) throw std::runtime_error("no actual root mass");
    auto ratios=[](const Mass& a,const Mass& b) {
        std::string s="[";
        for(size_t k=0;k<3;++k) s+=(k?",":"")+(b[k]>0?number(a[k]/b[k]):std::string("null"));
        return s+"]";
    };
    Metrics r, captures;
    r.flag("available",true);
    r.fields["rawTotals"]=array_json(Vec(total.begin(),total.end()));
    r.fields["terminal"]=ratios(terminal_mass,total);
    r.fields["expanded"]=ratios(searched,total);
    r.fields["anySurvivingCapture"]=ratios(playable_capture,total);
    r.set("nativeUtility",actual->utilities.at(index));
    r.set("nativeProbability",actual->rm.strategy.at(index));
    for (const auto& entry:replies) {
        const auto& v=entry.second;
        Metrics m;
        m.fields["available"]=ratios(v.available,total);
        m.fields["safe"]=ratios(v.safe,total);
        m.fields["expanded"]=ratios(v.expanded,total);
        m.fields["policyMass"]=ratios(v.played,total);
        m.fields["conditionalValue"]=ratios(v.value_sum,v.expanded);
        captures.fields[entry.first]=m.json();
    }
    r.fields["captures"]=captures.json();
    return r;
}
