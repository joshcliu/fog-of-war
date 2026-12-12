// Offline readout after resolving the target turn. The live policy is complete.
// Group by the full opponent recall ID, including their own actions and the new view.
Metrics concealment_snapshot(Hist actual_history, size_t choice) {
    struct World { State board; double mass=0., published=0.; };
    struct Bucket { std::map<std::string,World> worlds; double mass=0.; };
    std::map<Hist,Bucket> buckets;
    double total=0.,terminal_mass=0.;
    for(const auto& g:groups)for(size_t i=0;i<g.roots.size();++i){
        const auto& root=g.roots[i].node;
        for(size_t a=0;a<root->children.size();++a){
            double mass=g.reach*g.chance[i]*root->info->rm.strategy[a];
            if(mass<=0.)continue;
            total+=mass;
            const auto& child=root->children[a];
            if(child->terminal){terminal_mass+=mass;continue;}
            auto& bucket=buckets[child->histories[!me]];
            const auto fen=to_fen(child->board);
            auto& world=bucket.worlds.try_emplace(fen,World{child->board}).first->second;
            world.mass+=mass;bucket.mass+=mass;
            if(root->histories[me]==actual_history && a==choice)world.published+=mass;
        }
    }
    Metrics result;
    result.set("total",total);result.set("terminalMass",terminal_mass);result.set("allGroups",buckets.size());
    std::vector<std::pair<Hist,const Bucket*>> eligible;
    double ambiguous=0.,large=0.;
    for(const auto& [id,b]:buckets)if(b.worlds.size()>1){
        ambiguous+=b.mass;
        if(b.worlds.size()<=32)eligible.emplace_back(id,&b);else large+=b.mass;
    }
    std::sort(eligible.begin(),eligible.end(),[](const auto& x,const auto& y){
        if(x.second->mass!=y.second->mass)return x.second->mass>y.second->mass;
        return x.first<y.first;
    });
    result.set("ambiguousMass",ambiguous);result.set("oversizeMass",large);
    Metrics selected;
    for(size_t i=0;i<std::min<size_t>(6,eligible.size());++i){
        const auto& [id,bucket]=eligible[i];
        Metrics group,worlds;
        const auto& first=bucket->worlds.begin()->second.board;
        const auto view=observation(first,!me);
        const auto menu=actions(first);
        group.text("view",view);group.set("mass",bucket->mass);
        for(const auto& [fen,world]:bucket->worlds){
            const auto board=world.board;const auto list=actions(board);
            if(observation(board,!me)!=view || list.size()!=menu.size())
                throw std::runtime_error("inconsistent hidden group");
            std::vector<State> children;
            for(size_t a=0;a<list.size();++a){
                if(uci(list[a])!=uci(menu[a]))throw std::runtime_error("inconsistent hidden reply");
                children.push_back(::apply(board,list[a]));
            }
            // Isolated endpoint. Re-evaluate every reply at equal depth on all boards.
            // Repetition history beyond this diagram is deliberately excluded here.
            auto scores=evaluators.front()->children(board,list,children,now()+30.);
            Metrics values,entry;
            for(size_t a=0;a<list.size();++a)values.set(uci(list[a]),scores[a]*(me?1.:-1.));
            entry.set("mass",world.mass);entry.set("published",world.published);
            entry.fields["values"]=values.json();
            worlds.fields[fen]=entry.json();
        }
        group.fields["worlds"]=worlds.json(); selected.fields[std::to_string(id)]=group.json();
    }
    result.fields["selected"]=selected.json();
    return result;
}
