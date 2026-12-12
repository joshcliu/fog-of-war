// Included inside Search. Only the research launcher enables these paths.
int posterior_mode=0;  // 1 = reuse a matching subtree, 2 = rebuild its nodes
uint64_t posterior_seed=0,posterior_roster_hash=0;
size_t posterior_overlap=0,posterior_expanded_overlap=0,posterior_reused=0,posterior_duplicates=0;
double posterior_error=0.;

std::vector<Root> posterior_harvest(std::vector<Root> candidates,Hist history) {
    if(!weight_pool)throw std::logic_error("posterior draw without belief");
    RNG draw_roster(posterior_seed);
    const bool has_weights=weight_pool->weights.size()==weight_pool->states.size();
    weight_select(*weight_pool,weight_roots,has_weights?weight_top:0,&draw_roster);

    // One primary search root per exact selected board. If the same board was reached
    // along multiple enemy histories, keep its most plausible old path. Original tree
    // order breaks equal scores. Both arms use this rule before discarding any nodes.
    std::unordered_map<State,size_t,Hash> chosen;
    posterior_duplicates=0;dropped_on=0;weight_dropped=0;
    for(size_t i=0;i<candidates.size();++i){
        if((i&1023)==0)check_time(hard_deadline);
        const Root& r=candidates[i];
        if(r.node->histories[me]!=history)continue;
        if(!weight_selected.count(r.node->board)){++weight_dropped;continue;}
        auto [it,inserted]=chosen.emplace(r.node->board,i);
        if(!inserted){
            ++posterior_duplicates;
            if(r.like>candidates[it->second].like)it->second=i;
        }
    }
    dropped_on=weight_dropped+posterior_duplicates;
    posterior_overlap=chosen.size();posterior_expanded_overlap=0;posterior_reused=0;

    std::unordered_set<Hist> eligible_groups;
    std::vector<size_t> on,off;
    for(const auto& entry:chosen){
        size_t i=entry.second;
        Root& r=candidates[i];
        r.mass=weight_selected.at(entry.first).first;
        eligible_groups.insert(r.node->histories[!me]);
        posterior_expanded_overlap+=!r.node->children.empty();
        on.push_back(i);
    }
    std::sort(on.begin(),on.end(),[&](size_t a,size_t b){
        return weight_selected.at(candidates[a].node->board).second<weight_selected.at(candidates[b].node->board).second;
    });
    for(size_t i=0;i<candidates.size();++i){
        const Root& r=candidates[i];
        if(r.node->histories[me]!=history&&eligible_groups.count(r.node->histories[!me]))off.push_back(i);
    }
    size_t limit=roots_off_cap?roots_off_cap:SIZE_MAX;
    if(roots_off_ratio>0.)limit=std::min(limit,std::max(size_t(64),size_t(roots_off_ratio*on.size())));
    dropped_off=off.size()>limit?off.size()-limit:0;
    if(dropped_off){
        auto stronger=[&](size_t a,size_t b){
            const double wa=candidates[a].counter_reach*candidates[a].opponent_reach;
            const double wb=candidates[b].counter_reach*candidates[b].opponent_reach;
            return wa==wb?a<b:wa>wb;
        };
        std::nth_element(off.begin(),off.begin()+limit,off.end(),stronger);
        off.resize(limit);
        std::sort(off.begin(),off.end());
    }
    on.insert(on.end(),off.begin(),off.end());
    std::vector<Root> result;result.reserve(on.size());
    for(size_t i:on){
        Root& r=candidates[i];
        if(posterior_mode==2){
            // Preserve the path's observations, repetition and gadget outside option.
            // The next expansion recreates every action, child, leaf score and PRM.
            const NodePtr old=r.node;
            r.node=leaf(old->board,old->histories,old->trail->previous);
        }
        result.push_back(std::move(r));
    }
    if(posterior_mode==1)posterior_reused=posterior_expanded_overlap;
    return result;
}

void posterior_set_priors(Hist history){
    // Preserve each opponent infoset's old conditional mass split between our current
    // observation and its counterfactual siblings. Within the current observation use
    // the draw's represented board masses. Compensate the group prior for the on-path
    // fraction so conditioning the joint prior on our actual history recovers that draw.
    double total_prior=0.,total_mass=0.;
    size_t count=0;
    std::vector<std::pair<size_t,uint64_t>> fingerprint;
    for(auto& group:groups){
        double mass=0.,on_reach=0.,off_reach=0.;
        size_t own=0;
        for(const auto& r:group.roots){
            if(r.node->histories[me]==history){
                const auto it=weight_selected.find(r.node->board);
                if(it==weight_selected.end()||it->second.first!=r.mass)
                    throw std::logic_error("root outside posterior draw");
                ++own;++count;mass+=r.mass;on_reach+=r.counter_reach;
                uint64_t bits;static_assert(sizeof(bits)==sizeof(r.mass));
                std::memcpy(&bits,&r.mass,sizeof(bits));
                fingerprint.emplace_back(it->second.second,Hash{}(r.node->board)^(bits*1099511628211ULL));
            }else off_reach+=r.counter_reach;
        }
        if(!own||!(mass>0.))throw std::logic_error("orphan posterior opponent infoset");
        const size_t outside=group.roots.size()-own;
        const double reach=on_reach+off_reach;
        // A zero on-path reach says nothing about the conditional sibling split
        // once the current draw has explicitly placed positive mass on this board.
        const double on_fraction=outside==0?1.:(on_reach>0.?on_reach/reach:double(own)/double(group.roots.size()));
        group.alt=0.;
        for(size_t i=0;i<group.roots.size();++i){
            const Root& r=group.roots[i];
            if(r.node->histories[me]==history)group.chance[i]=on_fraction*r.mass/mass;
            else group.chance[i]=(1.-on_fraction)*(off_reach>0.?r.counter_reach/off_reach:1./outside);
            group.alt+=group.chance[i]*r.alternate.value_or(std::min(r.node->value,previous_value));
        }
        group.prior=mass/on_fraction;
        total_prior+=group.prior;total_mass+=mass;
    }
    if(count!=weight_selected.size()||!std::isfinite(total_prior)||!(total_mass>0.))
        throw std::logic_error("incomplete posterior roster or invalid priors");
    std::sort(fingerprint.begin(),fingerprint.end());
    posterior_roster_hash=1469598103934665603ULL;
    for(const auto& key:fingerprint)posterior_roster_hash=(posterior_roster_hash^key.second)*1099511628211ULL;
    double effective=0.;
    for(auto& group:groups){
        group.prior/=total_prior;
        for(size_t i=0;i<group.roots.size();++i)
            if(group.roots[i].node->histories[me]==history)effective+=group.prior*group.chance[i];
    }
    posterior_error=0.;
    for(const auto& group:groups)for(size_t i=0;i<group.roots.size();++i){
        const Root& r=group.roots[i];
        if(r.node->histories[me]==history)
            posterior_error=std::max(posterior_error,std::abs(group.prior*group.chance[i]/effective-r.mass/total_mass));
    }
    if(!(effective>0.)||posterior_error>1e-8)throw std::logic_error("posterior mass mismatch");
}
void posterior_metrics(Metrics& m) const {
    m.text("posteriorMode",posterior_mode==1?"warm":"cold");
    m.set("posteriorSelected",weight_selected.size());m.set("posteriorOverlap",posterior_overlap);
    m.set("posteriorExpandedOverlap",posterior_expanded_overlap);m.set("posteriorReused",posterior_reused);
    m.set("posteriorDuplicates",posterior_duplicates);m.set("posteriorPriorMaxError",posterior_error);
    m.text("posteriorRosterHash",std::to_string(posterior_roster_hash));
}
