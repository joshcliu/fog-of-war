    // Same paths and multiplicities that harvest() retains for our information set.
    bool covers_endpoint(Hist history,int target,double deadline) const {
        size_t matches=0,visits=0;
        auto walk=[&](auto&& self,const NodePtr& node)->bool {
            if((++visits&255)==0 && now()>=deadline)return false;
            int depth=ply(node->board);
            if(depth==target){
                if(!node->terminal && node->histories[me]==history)++matches;
            }else if(depth<target){
                for(const auto& child:node->children){
                    if(!self(self,child))return false;
                    if(matches>=min_worlds)break;
                }
            }
            return true;
        };
        for(const auto& group:groups)for(const auto& root:group.roots){
            if(!walk(walk,root.node))return false;
            if(matches>=min_worlds)return now()<deadline;
        }
        return false;
    }
