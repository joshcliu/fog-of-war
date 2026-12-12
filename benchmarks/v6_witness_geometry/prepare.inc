    std::unique_ptr<TurnGeometry> prepare_geometry(Hist history,int target,double deadline,const std::atomic<bool>& closed) const {
        auto stop=[&]{ return closed.load(std::memory_order_relaxed) || now()>=deadline; };
        if(stop())return nullptr;
        auto result=std::make_unique<TurnGeometry>(generation,history,target);
        try {
            std::pmr::unordered_set<Hist> opponents(&result->arena);
            size_t visited=0;
            auto walk=[&](auto&& self,const NodePtr& node,auto& visit)->bool {
                if((++visited&127)==0 && stop())return false;
                int p=ply(node->board);
                if(p==target && !node->terminal)visit(*node);
                else if(p<target)for(const auto& child:node->children)if(!self(self,child,visit))return false;
                return true;
            };
            auto traverse=[&](auto& visit){
                for(const auto& g:groups)for(const auto& r:g.roots)
                    if(stop() || !walk(walk,r.node,visit))return false;
                return true;
            };
            auto collect=[&](const Node& n){
                if(n.histories[me]==history)opponents.insert(n.histories[!me]);
            };
            auto prepare=[&](const Node& node){
                if(!node.children.empty() || !opponents.count(node.histories[!me])
                        || result->lookup(node.board) || stop())return;
                auto moves=actions(node.board);
                auto* data=static_cast<ChildGeometry*>(result->arena.allocate(moves.size()*sizeof(ChildGeometry),alignof(ChildGeometry)));
                for(size_t i=0;i<moves.size();++i){
                    if((i&7)==0 && stop())return;
                    auto& child=*new(data+i) ChildGeometry;
                    child.move=moves[i];child.child=::apply(node.board,moves[i]);
                    for(bool side:{false,true}){
                        const auto v=observation(child.child,side);
                        std::copy_n(v.data(),64,child.views[side].begin());
                    }
                }
                result->rows.emplace(node.board,GeometryRow{data,moves.size()});
            };
            if(traverse(collect) && !opponents.empty())traverse(prepare);
        }catch(const std::bad_alloc&){result->capped=true;}
        result->ended=now();
        return result;
    }
    TurnGeometry* geometry=nullptr;

