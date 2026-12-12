    struct ContestedLine {
        NodePtr root;
        size_t defense, retreat;
        Move capture;
    };
    bool contested_on=false,contested_fixed=false;
    std::vector<ContestedLine> contested_lines;
    uint64_t contested_defenses=0,contested_retreats=0,contested_recaptures=0;
    double contested_setup=0.,contested_loop_end=0.;
    bool contested_expired=false;
    void begin_contested(bool fixed,double end) {
        contested_lines.clear();
        contested_fixed=fixed;
        contested_loop_end=end;
        contested_setup=0.;
        contested_expired=false;
        contested_defenses=contested_retreats=contested_recaptures=0;
    }
    void find_contested() {
        const double start=now();
        const double end=contested_fixed?hard_deadline:std::min(contested_loop_end,start+.006);
        const size_t leader=std::max_element(actual->rm.strategy.begin(),actual->rm.strategy.end())-actual->rm.strategy.begin();
        const Move retreat=actual->actions.at(leader);
        const int worth[]={1,3,3,5,9,100};
        std::vector<std::pair<NodePtr,double>> choices;
        double total=0.;
        for(const auto& group:groups)for(size_t i=0;i<group.roots.size();++i){
            const auto& node=group.roots[i].node;
            if(node->info!=actual)continue;
            const double mass=group.prior*group.chance[i];
            if(mass>0.){total+=mass;choices.emplace_back(node,total);}
        }
        std::map<size_t,std::vector<ContestedLine>> by_move;
        std::unordered_set<const Node*> seen;
        size_t cursor=0;
        for(size_t sample=0;total>0. && sample<8;++sample){
            while(cursor+1<choices.size() && choices[cursor].second<total*(sample+.5)/8.)++cursor;
            const auto& root=choices[cursor].first;
            if(!seen.insert(root.get()).second)continue;
            const int victim=root->board.kind(retreat.from);
            if(victim<1||victim>3||root->board.kind(retreat.to)>=0)continue;
            if(!attacked(root->board,retreat.from,!me))continue;
            for(size_t a=0;a<actual->actions.size();++a){
                if(now()>=end){contested_setup=now()-start;contested_expired=true;return;}
                const Move defense=actual->actions[a];
                if(defense.from==retreat.from||defense.promotion>=0||root->board.kind(defense.to)>=0||
                   actual->utilities[a]+.5<actual->utilities[leader])continue;
                const auto& reply=root->children[a];
                if(reply->terminal||!survived(reply->board,me)||
                   (visible(reply->board,!me)&bit(defense.to)))continue;
                moves(reply->board,!me,[&](Move capture){
                    if(capture.to!=retreat.from)return;
                    const int attacker=reply->board.kind(capture.from);
                    if((attacker!=3 && attacker!=4)||worth[attacker]<worth[victim]+2)return;
                    const State after=::apply(reply->board,capture);
                    bool covered=false;
                    moves(after,me,[&](Move recapture){
                        if(recapture.from==defense.to && recapture.to==retreat.from &&
                           survived(::apply(after,recapture),me))covered=true;
                    });
                    if(covered)by_move[a].push_back({root,a,leader,capture});
                });
            }
        }
        std::vector<size_t> alternatives;
        for(const auto& item:by_move)alternatives.push_back(item.first);
        std::stable_sort(alternatives.begin(),alternatives.end(),[&](size_t a,size_t b){return actual->utilities[a]>actual->utilities[b];});
        for(size_t i=0;;++i){
            size_t before=contested_lines.size();
            for(size_t a:alternatives)if(i<by_move[a].size())contested_lines.push_back(by_move[a][i]);
            if(before==contested_lines.size())break;
        }
        contested_setup=now()-start;
        if(now()>=end){contested_expired=true;contested_lines.clear();}
    }
    NodePtr contested_target(uint64_t attempt,int& kind) {
        if(attempt==8)find_contested();
        if(attempt<8 || attempt%4)return {};
        for(const auto& line:contested_lines){
            const auto& reply=line.root->children.at(line.defense);
            if(reply->children.empty()){
                if(!reply->terminal && !reply->expanding){kind=1;return reply;}
                continue;
            }
            for(size_t i=0;i<reply->children.size();++i){
                const auto m=reply->info->actions[i];
                if(m.from!=line.capture.from || m.to!=line.capture.to)continue;
                const auto& ours=reply->children[i];
                if(ours->children.empty() && !ours->terminal && !ours->expanding){kind=2;return ours;}
            }
            const auto& alternative=line.root->children[line.retreat];
            if(alternative->children.empty() && !alternative->terminal && !alternative->expanding){
                kind=3;return alternative;
            }
        }
        return {};
    }
