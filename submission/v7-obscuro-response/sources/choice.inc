// Compare complete panels on v7's actual-information-set reach distribution.
size_t hidden_reply_choice(size_t incumbent, const WeightedRoots& panel, const Vec& mass, Metrics& log) const {
    if (panel.empty() || actual->actions.size() < 2 || !actual->rm.updates) return incumbent;
    const int turn = ply(panel.front().first->board)/2 + 1;
    if (turn < 5) return incumbent;
    const double started = now(), cutoff = std::min(hard_deadline, started + .018);
    const Vec& utility = actual->utilities;
    std::vector<size_t> shortlist;
    for (size_t a=0; a<utility.size(); ++a)
        if (a!=incumbent && utility[a] >= utility[incumbent]-.10) shortlist.push_back(a);
    if (shortlist.empty()) return incumbent;
    std::stable_sort(shortlist.begin(),shortlist.end(),[&](size_t a,size_t b){return utility[a]>utility[b];});
    if (shortlist.size()>5) shortlist.resize(5);
    shortlist.insert(shortlist.begin(),incumbent);
    Vec opportunity(shortlist.size()), loss(shortlist.size()), won(shortlist.size());
    std::vector<std::string> replies(shortlist.size());
    Vec max_mass(shortlist.size());
    log.flag("hiddenReplyAttempt",true); log.flag("obscuroResponse",true);
    for (size_t i=0; i<panel.size(); ++i) {
        const auto& root = *panel[i].first;
        if (root.info!=actual || root.children.size()!=utility.size()) return incumbent;
        if (mass[i]<=0.) continue;
        for (size_t j=0; j<shortlist.size(); ++j) {
            if (now() >= cutoff) {log.flag("hiddenReplyExpired",true); return incumbent;}
            const auto& child = *root.children[shortlist[j]];
            if (child.terminal) {
                if (child.value<0) loss[j] += mass[i];
                if (child.value>0) won[j] += mass[i];
                continue;
            }
            std::string likely;
            const auto descriptor=response_model::describe(root.board,actual->actions[shortlist[j]],child.board,&likely);
            const double probability=descriptor.eligible ? obscuro_response_probability(descriptor.features) : 0.;
            const double contribution=mass[i]*probability;
            opportunity[j]+=contribution;
            if (contribution>max_mass[j]) {max_mass[j]=contribution; replies[j]=likely;}
        }
    }
    if (now()>=cutoff) {log.flag("hiddenReplyExpired",true); return incumbent;}
    size_t best=0;
    double margin=0.;
    for (size_t j=1; j<shortlist.size(); ++j) {
        const double gain=opportunity[j]-opportunity[0];
        const double cost=std::max(0.,utility[incumbent]-utility[shortlist[j]]);
        if (loss[j]>loss[0]+1e-12 || won[j]+1e-12<won[0] || gain<.04) continue;
        // Discount the opponent model and give the native solver credit for
        // tactics it already prices. Utility uses v7's [-1,1] scale.
        const double improvement=.5*gain-cost;
        if (improvement>margin) {margin=improvement; best=j;}
    }
    log.flag("hiddenReplyCompared",true);
    log.flag("hiddenReplySwitch",best!=0);
    log.set("hiddenReplySeconds",now()-started);
    log.set("hiddenReplyBaseMass",opportunity[0]);
    log.set("hiddenReplyChosenMass",opportunity[best]);
    log.set("hiddenReplyMaxMass",*std::max_element(opportunity.begin(),opportunity.end()));
    if (best) {
        log.text("hiddenReplyOriginal",uci(actual->actions[incumbent]));
        log.text("hiddenReplyPredicted",replies[best]);
        log.set("hiddenReplyNativeCost",utility[incumbent]-utility[shortlist[best]]);
    }
    return shortlist[best];
}
