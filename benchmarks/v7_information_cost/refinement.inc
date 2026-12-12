    // All mutable scheduler state is accessed under the search mutex, except
    // setup before workers start and metrics after both workers have joined.
    int sight_mode=0; // 0 native, 1 flat allocation, 2 observation-weighted allocation
    struct SightWorld { NodePtr node; double weight; };
    std::vector<SightWorld> sight_worlds;
    Vec sight_mass, sight_priority;
    size_t sight_actions[2]{}, sight_index=0;
    unsigned sight_phase=0;
    bool sight_prepared=false;
    uint64_t sight_start_iter=0, sight_slots=0, sight_offers=0, sight_followups=0, sight_replies=0;
    double sight_full_prefix=0., sight_covered=0., sight_setup=0.;
    RNG sight_rng;
    uint64_t sight_seed=0;
    bool sight_fixed=false;

    void begin_sight(uint64_t seed) {
        sight_worlds.clear(); sight_mass.clear(); sight_priority.clear();
        sight_prepared=false; sight_phase=0; sight_index=0; sight_slots=sight_offers=sight_followups=sight_replies=0;
        sight_full_prefix=sight_covered=sight_setup=0.;
        sight_start_iter=iterations;
        sight_rng.seed(seed ^ (generation * 0x9e3779b97f4a7c15ULL));
    }
    void prepare_sight(double end) {
        sight_prepared=true;
        if(actual->actions.size()<2) return;
        const Vec& p=actual->rm.strategy;
        size_t top=std::max_element(p.begin(),p.end())-p.begin();
        size_t other=top==0?1:0;
        for(size_t i=0;i<p.size();i++)
            if(i!=top && actual->utilities[i]>actual->utilities[other]) other=i;
        if(std::abs(actual->utilities[top]-actual->utilities[other])>.12) return;
        sight_actions[0]=top; sight_actions[1]=other;
        std::vector<SightWorld> eligible;
        double total=0., covered=0., anchored=0.;
        size_t visited=0;
        for(const auto& g:groups) for(size_t i=0;i<g.roots.size();i++){
            if((++visited%64)==0 && now()>=end) return;
            const Root& root=g.roots[i];
            const NodePtr& node=root.node;
            if(node->histories[me]!=actual->identity.second) continue;
            double w=g.prior*g.chance[i];
            total+=w;
            if(root.fresh || w<=0 || node->children.size()!=p.size()) continue;
            if(node->children[top]->terminal || node->children[other]->terminal) continue;
            eligible.push_back({node,w});
            covered+=w;
            if(ply(node->board)-node->trail->depth<=1) anchored+=w;
        }
        if(total>0) sight_covered=covered/total;
        if(covered>0) sight_full_prefix=anchored/covered;
        if(eligible.size()<2 || now()>=end) return;
        // Quantile multiplicity retains probability mass, including duplicated paths.
        size_t count=std::min<size_t>(32,eligible.size());
        size_t i=0; double cumulative=eligible.front().weight;
        for(size_t j=0;j<count;j++){
            double target=(j+.5)*covered/count;
            while(i+1<eligible.size() && target>cumulative) cumulative+=eligible[++i].weight;
            if(!sight_worlds.empty() && sight_worlds.back().node==eligible[i].node)
                sight_worlds.back().weight+=1./count;
            else sight_worlds.push_back({eligible[i].node,1./count});
        }
        std::array<std::map<Hist,double>,2> masses;
        for(const auto& world:sight_worlds)
            for(size_t a=0;a<2;a++)
                masses[a][world.node->children[sight_actions[a]]->histories[me]]+=world.weight;
        if(masses[0].size()==1 && masses[1].size()==1) return;
        double sum=0.;
        for(const auto& world:sight_worlds){
            const auto& a=world.node->children[top]; const auto& b=world.node->children[other];
            double different=std::max(0., 2.-masses[0].at(a->histories[me])-masses[1].at(b->histories[me]));
            double w=world.weight*different*(a->histories[!me]==b->histories[!me]?2.:1.);
            sight_priority.push_back(w); sight_mass.push_back(world.weight); sum+=w;
        }
        if(sum<=0 || now()>=end){ sight_priority.clear(); sight_mass.clear(); return; }
        sight_priority=normalized(std::move(sight_priority));
    }
    NodePtr sight_leaf(uint64_t attempt, bool fixed, bool& followup) {
        if(iterations<=sight_start_iter) return {};
        if(!sight_prepared){
            double start=now();
            prepare_sight(fixed?hard_deadline:std::min(hard_deadline,start+.010));
            sight_setup=now()-start;
        }
        if(sight_mass.empty() || (attempt%8!=2 && attempt%8!=5)) return {};
        sight_slots++;
        if(sight_phase==0)
            sight_index=draw(sight_mode==2?sight_priority:sight_mass,sight_rng);
        unsigned phase=sight_phase;
        sight_phase=(sight_phase+1)%4;
        NodePtr reply=sight_worlds[sight_index].node->children[sight_actions[phase%2]];
        if(phase<2) {
            if(reply->terminal || reply->expanding || !reply->children.empty()) return {};
            sight_offers++; return reply;
        }
        if(reply->terminal || reply->expanding || reply->fresh || reply->children.empty()) return {};
        // Opponent response distribution is shared by its native information set.
        const auto& strategy=reply->info->rm.strategy;
        NodePtr next=reply->children[draw(strategy,sight_rng)];
        if(next->terminal || next->expanding || !next->children.empty()) return {};
        followup=true; sight_offers++; return next;
    }
