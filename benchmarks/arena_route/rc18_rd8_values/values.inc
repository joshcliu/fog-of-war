        // Search has already committed. Read immutable action values, group weights and retained trails.
        if(const char* marker=std::getenv("FOW_POSTMORTEM_MARKER")){
            std::ifstream armed(marker);
            if(armed.good()){
                std::ofstream detail(std::getenv("FOW_RD8_VALUES"));
                detail.precision(17);
                for(size_t a=0;a<actual->actions.size();++a)
                    detail<<"action\t"<<uci(actual->actions[a])<<"\t"<<actual->utilities[a]<<"\t"<<actual->cf_values[a]
                          <<"\t"<<actual->rm.strategy[a]<<"\t"<<actual->rm.q[a]<<"\t"<<actual->rm.pred[a]<<"\n";
                size_t ordinal=0;
                for(const auto& g:groups)for(size_t k=0;k<g.roots.size();++k){
                    const auto& r=g.roots[k];const auto& n=r.node;
                    if(n->histories[me]!=history)continue;
                    ++ordinal;
                    detail<<"root\t"<<ordinal<<"\t"<<to_fen(n->board)<<"\t"<<g.prior*g.chance[k]<<"\t"<<g.reach*g.chance[k]
                          <<"\t"<<n->histories[me]<<"\t"<<n->histories[!me]<<"\t"<<r.fresh<<"\t"<<n->trail->depth<<"\n";
                    for(auto trail=n->trail;trail;trail=trail->previous)
                        detail<<"trail\t"<<ordinal<<"\t"<<trail->depth<<"\t"<<to_fen(trail->position)<<"\n";
                    for(size_t a=0;a<actual->actions.size();++a){
                        const auto& c=n->children.at(a);
                        detail<<"cell\t"<<ordinal<<"\t"<<uci(actual->actions[a])<<"\t"<<c->value<<"\t"<<value(c)
                              <<"\t"<<c->terminal<<"\t"<<c->children.size()<<"\n";
                        if(c->children.empty())continue;
                        for(size_t b=0;b<c->children.size();++b){
                            const auto& p=c->children[b];
                            detail<<"response\t"<<ordinal<<"\t"<<uci(actual->actions[a])<<"\t"<<uci(c->info->actions.at(b))
                                  <<"\t"<<c->info->rm.strategy.at(b)<<"\t"<<p->value<<"\t"<<value(p)<<"\t"<<p->terminal
                                  <<"\t"<<p->children.size()<<"\n";
                        }
                    }
                }
            }
        }
