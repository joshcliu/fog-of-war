// Inspect the final policy without changing search, sampled worlds or RNG.
#pragma once
namespace obscuro {
inline std::string recapture_report(const Search& search, const Pool& belief, Move action) {
    if (!search.actual || belief.states.empty() || belief.overflow_updates)
        throw std::runtime_error("missing exact current information set");
    const auto& menu = search.actual->actions;
    auto pos = std::find_if(menu.begin(),menu.end(),[&](Move m){return uci(m)==uci(action);});
    if (pos==menu.end()) throw std::runtime_error("queried illegal capture");
    size_t index = pos-menu.begin();
    struct Entry { const Node* child; double weight; };
    std::vector<Entry> entries;
    double total=0.;
    for (const auto& group: search.groups) for (size_t i=0;i<group.roots.size();++i) {
        const auto& node=group.roots[i].node;
        if (node->info!=search.actual) continue;
        double w=group.reach*group.chance[i];
        if (!std::isfinite(w) || w<0.) throw std::runtime_error("invalid root weight");
        entries.push_back({node->children.at(index).get(),w}); total+=w;
    }
    if (entries.empty()) throw std::runtime_error("missing actual roots");
    std::map<std::string,Vec> grouped;
    double available_mass=0., policy_mass=0., expanded_mass=0., terminal_mass=0.;
    size_t available_worlds=0;
    for (const auto& world: belief.states) {
        auto next=::apply(world,action);
        if (attacked(next,action.to,next.turn) && !terminal(next)) ++available_worlds;
    }
    for (const auto& entry:entries) {
        const auto& node=*entry.child;
        const auto& b=node.board;
        double w=total==0.?1./entries.size():entry.weight/total;
        if (node.terminal) { terminal_mass+=w;continue; }
        if (!attacked(b,action.to,b.turn)) continue;
        const auto moveset=actions(b);
        const auto known=search.infos.find({b.turn,node.histories[b.turn]});
        bool covered=known!=search.infos.end();
        double native=0.;size_t count=0;
        for(size_t i=0;i<moveset.size();++i){
            if(covered && uci(moveset[i])!=uci(known->second->actions.at(i)))
                throw std::runtime_error("private reply menu mismatch");
            if(moveset[i].to==action.to) {
                ++count;
                if(covered) native+=known->second->rm.strategy.at(i);
            }
        }
        if(!count)throw std::runtime_error("missing recapture");
        auto& row=grouped.try_emplace(observation(b,b.turn),5,0.).first->second;
        row[0]+=w;
        row[1]+=w*double(count)/moveset.size();
        row[2]+=w*native;
        row[3]+=w*int(covered);
        if(!covered) row[4]+=w*double(count)/moveset.size();
        available_mass+=w;policy_mass+=covered?w:0.;expanded_mass+=node.info?w:0.;
    }
    Metrics views;
    for(const auto& [key,v]:grouped) views.fields[key]=array_json(v);
    Metrics m;
    m.fields["views"]=views.json();m.set("roots",entries.size());m.set("positions",belief.states.size());
    m.set("availableBoards",available_worlds);m.set("rootAvailability",available_mass);
    m.set("policyMass",policy_mass);m.set("expandedMass",expanded_mass);m.set("terminalMass",terminal_mass);
    m.flag("zeroReach",total==0.);return m.json();
}
}
