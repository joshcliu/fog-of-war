// Offline export of the challenger's private tree after the worker joins.
namespace fixed_opponent {
using namespace obscuro;

inline void describe(const Agent& bot,std::ostream& out) {
    auto roots=committed_defender::support(bot);
    out<<"{\"perspective\":"<<(bot.search->me?"true":"false")<<",\"roots\":[";
    for(size_t i=0;i<roots.size();++i) out<<(i?",":"")<<i;
    out<<"],\"weights\":[";
    std::vector<NodePtr> nodes;
    for(const auto& [node,mass]:roots) {
        out<<(nodes.empty()?"":",")<<number(mass);nodes.push_back(node);
    }
    out<<"],\"nodes\":{";
    std::map<Identity,size_t> ids;
    for(size_t i=0;i<nodes.size();++i) {
        auto node=nodes[i];
        out<<(i?",":"")<<quote(std::to_string(i))<<":";
        if(node->children.empty()) {
            out<<"{\"children\":[],\"whiteValue\":"<<number(node->value*(bot.search->me?1.:-1.))<<"}";
            continue;
        }
        const auto& info=*node->info;
        if(info.identity!=Identity{node->board.turn,node->histories[node->board.turn]} ||
           node->children.size()!=info.actions.size())
            throw std::logic_error("Inconsistent private node");
        const auto id=ids.emplace(info.identity,ids.size()).first->second;
        out<<"{\"info\":"<<id<<",\"owner\":"<<(info.player?"true":"false")<<",\"keys\":[";
        for(size_t a=0;a<info.actions.size();++a) out<<(a?",":"")<<quote(uci(info.actions[a]));
        out<<"],\"probabilities\":"<<array_json(info.rm.strategy)<<",\"updates\":"<<info.rm.updates
           <<",\"children\":[";
        for(size_t a=0;a<node->children.size();++a) {
            out<<(a?",":"")<<nodes.size();nodes.push_back(node->children[a]);
        }
        out<<"]}";
    }
    out<<"}}"<<std::endl;
}
}
