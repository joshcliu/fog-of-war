#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

static size_t index(const NodePtr& node, const std::string& name) {
    auto& list=node->info->actions;
    for(size_t i=0;i<list.size();++i) if(uci(list[i])==name) return i;
    throw std::logic_error("fixture action missing");
}

static Metrics run(const std::string& mode, bool open, bool short_clock) {
    Recall recall;
    RNG rng(723);
    std::vector<std::unique_ptr<Evaluator>> evals;
    evals.emplace_back(std::make_unique<Evaluator>("",true));
    Search s(true,recall,evals,rng);
    auto& e=*evals[0];
    auto root=s.leaf(from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),{0,0});
    assert(s.expand(root,e));
    auto a=root->children[index(root,"e2e4")], b=root->children[index(root,"d2d4")];
    assert(s.expand(a,e));
    assert(s.expand(a->children[index(a,"e7e5")],e));
    if(open) assert(s.expand(b,e));
    assert(a->histories[false]==b->histories[false]);
    Group g;g.roots.emplace_back(root);g.prior=1;g.chance={1};
    s.groups.push_back(g);s.actual=root->info;
    s.selector=std::make_shared<Info>(Identity{false,0},std::vector<Move>(1));
    s.update_reaches();
    s.actual->rm.strategy.assign(s.actual->actions.size(),1./double(s.actual->actions.size()));
    root->fresh=false;a->fresh=false;b->fresh=false;
    s.rc21_draw=rng;s.rc21_stable.assign(s.actual->actions.size(),true);
    std::string choice;
    auto receipt=s.extra_work(mode,"e2e4","d2d4",4167,"origin",short_clock?now()-1.:infinity,choice);
    if(short_clock) {
        assert(receipt.fields.at("complete")=="false" && receipt.fields.at("reason")=="\"bank\"");
        assert(receipt.fields.at("published")=="0" && receipt.fields.at("updates")=="0" && choice=="e2e4");
    } else {
        assert(receipt.fields.at("complete")=="true");
        assert(receipt.fields.at("published")=="2" && receipt.fields.at("updates")=="8");
        assert(receipt.fields.at("resolvedBefore")=="[true,false]");
        if(mode=="paired") assert(receipt.fields.at("resolvedAfter")=="[true,true]");
        assert(index(root,choice)<root->children.size());
    }
    return receipt;
}

int main() {
    initialize();
    for(bool open:{false,true}) {
        const auto p=run("paired",open,false), i=run("independent",open,false);
        assert(p.fields.at("proposalKey")==i.fields.at("proposalKey"));
        assert(p.fields.at("proposal")==i.fields.at("proposal"));
    }
    run("paired",false,true);
    std::cout<<"qualified paired, independent and elapsed-bank work"<<std::endl;
}
