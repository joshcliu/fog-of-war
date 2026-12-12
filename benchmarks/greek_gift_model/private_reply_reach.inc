// Read after all solver workers have joined and the native move has been selected.
if (threat_root_ply == probe_ply) {
    const std::string own = std::getenv("FOGITOS_PROBE_ACTION");
    auto it = std::find_if(actual->actions.begin(),actual->actions.end(),
                           [&](Move action){return uci(action)==own;});
    if (it==actual->actions.end()) throw std::runtime_error("Archived own action outside private menu");
    const auto index = static_cast<size_t>(it-actual->actions.begin());
    using Scores = std::map<std::string,double>;
    Scores available,listed,followed,prediction,baseline;
    double terminal_mass=0.;
    int positive=0;
    for (size_t i=0;i<weighted.size();++i) {
        double mass=weights[i];
        if (mass<=0.) continue;
        ++positive;
        const auto& node=weighted[i].first->children.at(index);
        if (node->terminal) {terminal_mass+=mass;continue;}
        const auto menu=actions(node->board);
        const auto view=observation(node->board,node->board.turn);
        const auto context=private_reply::private_reply_scores(private_reply::ReplyOrder::learned,view,node->board.turn,menu);
        const auto captures=private_reply::private_reply_scores(private_reply::ReplyOrder::captures,view,node->board.turn,menu);
        for (size_t k=0;k<menu.size();++k) {
            const auto move=uci(menu[k]);
            available[move]+=mass;
            prediction[move]+=mass*context[k];
            baseline[move]+=mass*captures[k];
        }
        if (node->children.empty()) continue;
        for (size_t k=0;k<node->children.size();++k) {
            const auto move=uci(node->info->actions.at(k));
            listed[move]+=mass;
            if (node->children[k]->terminal || !node->children[k]->children.empty()) followed[move]+=mass;
        }
    }
    auto serialize=[](const Scores& scores) {
        Metrics object;
        for (const auto& [key,v]:scores) object.set(key,v);
        return object.json();
    };
    m.set("positiveRoots",positive);
    m.set("afterOwnTerminalMass",terminal_mass);
    m.fields["available"]=serialize(available);
    m.fields["listed"]=serialize(listed);
    m.fields["followed"]=serialize(followed);
    m.fields["forecast"]=serialize(prediction);
    m.fields["captureForecast"]=serialize(baseline);
}
