#include "belief.cpp"
#include "adaptive.hpp"
#include <iostream>

int main(int argc,char** argv) {
    using namespace obscuro;
    if (argc!=2) return 1;
    initialize();
    Pool pool(true,4000000);
    auto node=std::make_shared<Node>();
    node->board=pool.states.front();
    auto work=std::make_shared<Search::PreparedRoot>(node);
    work->list.push_back(parse_move("e2e4"));
    work->boards.push_back(::apply(node->board,work->list[0]));
    Evaluator uci(argv[1]);
    bool timeout=false,exception=false;
    {
        Search::RootScorer worker;
        auto expired=worker.score(work,uci,now()-1);
        try { expired.get(); } catch (const Deadline&) { timeout=true; }
        uci.cache[to_fen(node->board)]={};
        auto invalid=worker.score(work,uci,now()+10);
        try { invalid.get(); }
        catch (const std::runtime_error& e) {
            exception=std::string(e.what()).find("omitted nonterminal move")!=std::string::npos;
        }
        uci.cache.clear();
        auto current=worker.score(work,uci,now()+10).get();
        if (current.size()!=1 || !std::isfinite(current[0])) return 2;
    }
    if (!timeout || !exception || uci.calls!=1) return 3;
    std::cout<<"{\"expiredRejected\":true,\"workerErrorDelivered\":true,\"nextRequestSucceeded\":true}\n";
}
