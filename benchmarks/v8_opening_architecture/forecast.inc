// Post-choice diagnostic shared by all four actors. Uses only private search paths.
void log_reply_forecast(const WeightedRoots& roots_,const Vec& weights,size_t choice,Metrics& m){
    if(roots_.empty() || own_turn>8)return;
    const double end=std::min(hard_deadline,now()+.015);
    RNG diagnostic(880719+own_turn);const double offset=std::generate_canonical<double,53>(diagnostic);
    std::map<std::string,double> probs;
    size_t i=0;double cdf=weights[0],modeled=0.,terminal_mass=0.;
    try{
        for(unsigned k=0;k<32;++k){
            check_time(end);
            while(cdf<(k+offset)/32 && i+1<weights.size()){
                cdf+=weights[++i];if(!(i%256))check_time(end);
            }
            const auto& n=roots_[i].first->children.at(choice);
            if(n->terminal){terminal_mass+=1./32;continue;}
            auto menu=actions(n->board);
            const auto where=infos.find({!me,n->histories[!me]});
            const bool known=where!=infos.end();modeled+=known/32.;
            if(known && where->second->actions.size()!=menu.size())throw std::runtime_error("reply forecast size");
            for(size_t j=0;j<menu.size();++j){
                if(known && uci(where->second->actions[j])!=uci(menu[j]))throw std::runtime_error("reply forecast menu");
                double prob=known ? .9*where->second->rm.strategy[j]+.1/menu.size() : 1./menu.size();
                probs[uci(menu[j])]+=prob/32;
            }
        }
        Metrics table;for(const auto& p:probs)table.set(p.first,p.second);
        m.fields["openingReplyDistribution"]=table.json();
        m.set("modeledReplyMass",modeled);m.set("terminalReplyMass",terminal_mass);
    }catch(const Deadline&){m.flag("forecastDeadline",true);}
}
