    PlacementClient* placement_client=nullptr;
    uint64_t placement_seed=0;
    struct ChanceState { double prior,alt; Vec chance; };
    std::vector<ChanceState> structural;
    struct PriorStats {
        size_t distinct=0,scored=0;
        double seconds=0,mass=0,variation=0,knight_before=0,knight_after=0;
        bool expired=false,invalid=false,transport=false;
    } prior_stats;

    void restore_chance() {
        prior_stats={};
        if(structural.empty()) return;
        const double start=now();
        if(groups.size()!=structural.size()) throw std::logic_error("structural prior size");
        for(size_t g=0;g<groups.size();++g){
            groups[g].prior=structural[g].prior;
            groups[g].alt=structural[g].alt;
            groups[g].chance.swap(structural[g].chance);
        }
        structural.clear();
        update_reaches();
        prior_stats.seconds=now()-start;
    }

    template<class Scorer>
    void weight_placements(Hist history,double end,Scorer score) {
        auto check_prior_time=[&](){if(now()>=end) throw PriorTimeout{};};
        auto& stats=prior_stats;
        std::map<Placement,double> masses;
        size_t visits=0;
        for(const auto& group:groups){
            for(size_t i=0;i<group.roots.size();++i){
                if((++visits&255)==0) check_prior_time();
                const auto& node=*group.roots[i].node;
                double mass=group.prior*group.chance[i];
                if(node.histories[me]==history && mass>0) masses[enemy_placement(node.board,me)]+=mass;
            }
        }
        stats.distinct=masses.size();
        if(masses.size()<2) return;
        std::vector<Placement> keys;
        keys.reserve(std::min<size_t>(256,masses.size()));
        // Reservoir sampling among distinct placements, with a private RNG
        // independent of both the actor strategy and the learned scores.
        RNG selection(placement_seed ^ (generation*0x9e3779b97f4a7c15ULL) ^ uint64_t(me));
        size_t seen=0;
        for(const auto& item:masses){
            ++seen;
            if((seen&255)==0) check_prior_time();
            if(keys.size()<256) keys.push_back(item.first);
            else {
                size_t j=std::uniform_int_distribution<size_t>(0,seen-1)(selection);
                if(j<keys.size()) keys[j]=item.first;
            }
        }
        check_prior_time();
        Vec logits=score(keys,end);
        if(logits.size()!=keys.size()) throw PriorInvalid{};
        const double high=*std::max_element(logits.begin(),logits.end());
        double total_exp=0, original_mass=0;
        for(size_t i=0;i<keys.size();++i){
            if(!std::isfinite(logits[i])) throw PriorInvalid{};
            logits[i]=std::exp(logits[i]-high);
            total_exp+=logits[i];original_mass+=masses.at(keys[i]);
        }
        std::map<Placement,double> factors;
        for(size_t i=0;i<keys.size();++i)
            factors[keys[i]]=.5+.5*(original_mass*logits[i]/total_exp)/masses.at(keys[i]);
        // Stage every group, including the conditional chance on unaffected
        // paths in a group whose overall mass changes. Publish in one swap.
        std::vector<ChanceState> replacements;
        replacements.reserve(groups.size());
        double tv=0,total_before=0,total_after=0,knight_before=0,knight_after=0;
        for(const auto& group:groups){
            ChanceState next{0,0,{}};
            next.chance.reserve(group.chance.size());
            for(size_t i=0;i<group.roots.size();++i){
                if((++visits&255)==0) check_prior_time();
                const auto& node=*group.roots[i].node;
                double before=group.prior*group.chance[i], after=before;
                if(node.histories[me]==history && before>0){
                    auto factor=factors.find(enemy_placement(node.board,me));
                    if(factor!=factors.end()) after*=factor->second;
                    if(node.board.pieces[1]&node.board.colors[!me]&bit(42)){
                        knight_before+=before;knight_after+=after;
                    }
                }
                tv+=.5*std::abs(after-before);
                next.chance.push_back(after);next.prior+=after;
            }
            total_before+=group.prior;total_after+=next.prior;
            if(next.prior>0){
                for(size_t i=0;i<next.chance.size();++i){
                    next.chance[i]/=next.prior;
                    const auto& r=group.roots[i];
                    next.alt+=next.chance[i]*r.alternate.value_or(std::min(r.node->value,previous_value));
                }
            }else{next.chance=group.chance;next.alt=group.alt;}
            replacements.push_back(std::move(next));
        }
        if(!std::isfinite(total_after)||std::abs(total_after-total_before)>1e-8)
            throw PriorInvalid{};
        check_prior_time();
        for(size_t g=0;g<groups.size();++g){
            std::swap(groups[g].prior,replacements[g].prior);
            std::swap(groups[g].alt,replacements[g].alt);
            groups[g].chance.swap(replacements[g].chance);
        }
        structural=std::move(replacements);
        stats.scored=keys.size();stats.mass=original_mass;stats.variation=tv;
        stats.knight_before=knight_before;stats.knight_after=knight_after;
    }

    void apply_private_prior(Hist history){
        const double start=now();
        double end=std::min(start+.250-prior_stats.seconds,hard_deadline-.08);
        try {
            if(start>=end) throw PriorTimeout{};
            weight_placements(history,end,[&](const auto& keys,double until){
                return placement_client->evaluate(keys,until);
            });
        }catch(const PriorTimeout&){prior_stats.expired=true;}
        catch(const PriorInvalid&){prior_stats.invalid=true;}
        catch(const std::runtime_error& e){
            prior_stats.transport=true;
            std::cerr<<"placement worker: "<<e.what()<<std::endl;
        }
        prior_stats.seconds+=now()-start;
    }
