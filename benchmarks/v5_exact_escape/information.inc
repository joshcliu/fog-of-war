    if(kind=="action-information"){
        std::string colour,line;
        std::getline(std::cin,colour);
        if(colour!="white" && colour!="black")throw std::runtime_error("missing side");
        bool side=colour=="white";
        Agent agent(side,*options,true);
        while(std::getline(std::cin,line)){
            if(line.rfind("move ",0)==0)agent.record_move(parse_move(line.substr(5)));
            else if(line.rfind("observe ",0)==0)agent.observe(line.substr(8));
            else if(line.rfind("update ",0)==0){
                agent.reference_update(now(),std::stod(line.substr(7)));
                Metrics row;row.set("positions",agent.belief.states.size());
                row.set("overflow",agent.belief.overflow_updates);std::cout<<row.json()<<std::endl;
            }else if(line=="information"){
                const auto& states=agent.belief.states;
                if(states.empty() || agent.belief.overflow_updates)throw std::runtime_error("not exact");
                auto menu=actions(states.front());
                std::vector<size_t> losses(menu.size());
                const auto view=observation(states.front(),side);
                std::array<std::array<std::vector<size_t>,13>,64> groups;
                std::array<std::array<size_t,13>,64> sizes{};
                for(auto& sq:groups)for(auto& piece:sq)piece.assign(menu.size(),0);
                size_t forced=0;
                for(const auto& board:states){
                    std::vector<size_t> losing;
                    for(size_t a=0;a<menu.size();++a){
                        if(Search::exposed(board,menu[a])){
                            ++losses[a];losing.push_back(a);
                        }
                    }
                    if(losing.size()==menu.size())++forced;
                    for(int s=0;s<64;++s){
                        if(view[s]!='?')continue;
                        int k=board.kind(s);
                        size_t group=k<0?0:1+k+6*bool(board.colors[1]&bit(s));
                        ++sizes[s][group];
                        for(auto a:losing)++groups[s][group][a];
                    }
                }
                size_t common=*std::min_element(losses.begin(),losses.end());
                Metrics all,by_square;
                for(size_t a=0;a<menu.size();++a)all.set(uci(menu[a]),losses[a]);
                for(int s=0;s<64;++s){
                    if(view[s]!='?')continue;
                    size_t total=0,mass=0;
                    for(size_t g=0;g<13;++g){
                        total+=*std::min_element(groups[s][g].begin(),groups[s][g].end());
                        mass+=sizes[s][g];
                    }
                    if(mass!=states.size() || total<forced || total>common)throw std::runtime_error("information ordering");
                    std::string name{char('a'+s%8),char('1'+s/8)};
                    by_square.set(name,total);
                }
                Metrics result;result.set("worlds",states.size());result.set("unavoidable",forced);
                result.set("commonMin",common);result.fields["all"]=all.json();
                result.fields["bySquare"]=by_square.json();std::cout<<result.json()<<std::endl;
            }else throw std::runtime_error("bad transcript");
        }return 0;
    }
