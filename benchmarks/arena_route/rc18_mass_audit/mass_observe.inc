    std::vector<mass_audit::Board> mass_rows;
    std::unordered_map<State,size_t,Hash> mass_ids;
    mass_audit::Effect mass_effect;
    void observe_mass(Hist history){
        std::vector<std::vector<mass_audit::Member>> recorder;
        std::vector<double> priors;
        for(const auto& group:groups){
            recorder.emplace_back();
            for(const auto& r:group.roots){
                if(r.node->histories[me]!=history)continue;
                const auto it=mass_ids.find(r.node->board);
                recorder.back().push_back({it==mass_ids.end()?mass_audit::missing:it->second,r.by_weight,r.mass});
            }
            priors.push_back(group.prior);
        }
        mass_effect=mass_audit::measure(mass_rows,recorder,priors,prior_weight);
    }
    void mass_note(Metrics& m) const {
        const auto& e=mass_effect;
        m.set("auditMassSelected",e.selected);m.set("auditMassActual",e.stock);
        m.set("auditMassFirst",e.first_stock);m.set("auditMassFixedFirst",e.first_corrected);
        m.set("auditMassTV",e.tv_mass);m.set("auditPriorTV",e.tv_prior);m.set("auditPriorMax",e.max_prior);
        m.set("auditMassPartial",e.partial);m.set("auditMassFreshReplacement",e.rebuilt);
        m.set("auditMassAlreadyFresh",e.absent_old);m.set("auditMassMultiOnPathGroups",e.multi);
        m.set("auditMassIgnoredPositiveMembers",e.ignored);
        if(const char* p=std::getenv("FOW_CARRY_AUDIT_PREP_TURN")){
            if(!roots.empty() && 1+ply(roots[0].node->board)/2==1+int(std::stoul(p))){
                std::string text="[";
                for(const auto& b:mass_rows){
                    if(text.size()>1)text+=",";
                    text+=array_json({double(b.index),b.selected,double(b.old),double(b.carried),
                                      double(b.fresh),b.stock,b.first_stock,b.first_corrected});
                }
                text+="]";m.fields["auditMassByBoard"]=text;
            }
        }
    }
