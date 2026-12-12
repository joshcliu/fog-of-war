// Inside Search. Retain the exact distribution used by the ordinary choice
// before its draw and before the independent whole-belief king safety check.
Vec rc23_submission_policy;

struct PolicyPair {
    size_t stock, rival;
    bool tie_used_raw;
};

PolicyPair policy_pair(const std::string& submitted) const {
    if(!actual) throw std::logic_error("RC23 missing root infoset");
    const size_t n=actual->actions.size();
    if(rc23_submission_policy.size()!=n || actual->rm.strategy.size()!=n || actual->utilities.size()!=n)
        throw std::logic_error("RC23 inconsistent root policy");
    const auto& raw=actual->rm.strategy;
    const auto& played=rc23_submission_policy;
    size_t stock=n, rival=n;
    for(size_t i=0;i<n;++i) {
        if(!std::isfinite(raw[i]) || !std::isfinite(played[i]) || !std::isfinite(actual->utilities[i]) ||
           raw[i]<0. || played[i]<0. || raw[i]>1.+1.e-12 || played[i]>1.+1.e-12)
            throw std::logic_error("RC23 invalid root policy value");
        if(uci(actual->actions[i])==submitted) {stock=i;continue;}
        if(played[i]==0. && raw[i]==0.) continue;
        // Frozen action menus are already sorted by UCI. Equal pairs keep the
        // first index, including positive raw ties after one-hot purification.
        if(rival==n || std::tie(played[i],raw[i])>std::tie(played[rival],raw[rival])) rival=i;
    }
    if(stock==n) throw std::logic_error("RC23 submitted action missing from current menu");
    bool tie_used_raw=false;
    if(rival!=n) for(size_t i=0;i<n;++i) {
        if(i!=stock && played[i]==played[rival] && raw[i]<raw[rival]) {tie_used_raw=true;break;}
    }
    return {stock,rival,tie_used_raw};
}
