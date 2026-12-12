// Preserve the two floating-point recurrences independently. The original CFR
// dot product and value_visit's positive-support sum can round differently.
inline void joint_cfr_values(const WeightedRoots& roots, bool player, bool me, double deadline, Vec& values) {
    struct Accum { Info* info; Vec utility; double mass=0.; };
    std::vector<Accum> accum;
    std::unordered_map<Info*,size_t> indices;
    const double sign=player==me?1.:-1.;
    uint64_t visited=0;
    std::function<double(const NodePtr&,double,double*)> descend =
        [&](const NodePtr& node,double reach,double* policy_value) {
            if((++visited & 1023)==0) check_time(deadline);
            node->fresh=false;
            if(node->children.empty()) {
                if(policy_value) *policy_value=node->value;
                return node->value;
            }
            auto& info=*node->info;
            const auto& p=info.rm.strategy;
            double total=0.;
            if(info.player==player) {
                Vec action_values;
                action_values.reserve(p.size());
                for(size_t a=0;a<p.size();++a) {
                    double child_value=0.;
                    bool supported=policy_value && p[a]>0.;
                    action_values.push_back(descend(node->children[a],reach,supported ? &child_value : nullptr));
                    if(supported) total+=p[a]*child_value;
                }
                if(policy_value) *policy_value=total;
                auto [it,inserted]=indices.emplace(&info,accum.size());
                if(inserted) accum.push_back({&info,Vec(p.size()),0.});
                auto& entry=accum[it->second];
                entry.mass+=reach;
                for(size_t a=0;a<p.size();++a) entry.utility[a]+=sign*reach*action_values[a];
                return dot(p,action_values);
            }
            double result=0.;
            for(size_t a=0;a<p.size();++a) if(p[a]>0.) {
                double child_value=0.;
                result+=p[a]*descend(node->children[a],reach*p[a],policy_value ? &child_value : nullptr);
                if(policy_value) total+=p[a]*child_value;
            }
            if(policy_value) *policy_value=total;
            return result;
        };
    values.clear();
    values.reserve(roots.size());
    for(auto& [node,reach]:roots) {
        double expected=0.;
        if(reach>0.) descend(node,reach,&expected);
        values.push_back(expected);
    }
    for(auto& entry:accum) {
        auto& info=*entry.info;
        info.cf_values=entry.utility;
        for(size_t a=0;a<entry.utility.size();++a) info.utilities[a]=entry.mass ? entry.utility[a]/entry.mass : 0.;
        info.rm.observe(entry.utility);
    }
}
