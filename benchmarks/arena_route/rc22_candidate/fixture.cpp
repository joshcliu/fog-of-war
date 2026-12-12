#include "belief.cpp"
#include "adaptive.hpp"
#include <cassert>
using namespace obscuro;

static size_t index(const NodePtr& node,const std::string& name) {
    const auto& moves=node->info->actions;
    for(size_t i=0;i<moves.size();++i) if(uci(moves[i])==name) return i;
    throw std::logic_error("fixture move missing");
}

enum class Case {strong, gap, saturated, noReach, leading, missing, expired};

static Metrics run(const std::string& mode,Case test) {
    Recall recall;
    RNG rng(723);
    std::vector<std::unique_ptr<Evaluator>> evals;
    evals.emplace_back(std::make_unique<Evaluator>("",true));
    Search s(true,recall,evals,rng);
    auto& evaluator=*evals.front();
    auto root=s.leaf(from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),{0,0});
    assert(s.expand(root,evaluator));
    const auto i4=index(root,"e2e4"), id=index(root,"d2d4");
    const auto a=root->children[i4], b=root->children[id];
    assert(s.expand(a,evaluator));
    const auto e5=index(a,"e7e5"), d5=index(a,"d7d5");
    assert(s.expand(a->children[e5],evaluator));
    assert(s.expand(a->children[d5],evaluator));
    if(test!=Case::missing) {
        assert(s.expand(b,evaluator));
        b->children[e5]->value=test==Case::saturated?1.:.95;
        b->children[d5]->value=test==Case::saturated?1.:-.90;
    } else b->value=.2;
    assert(a->histories[false]==b->histories[false]);
    a->info->rm.strategy.assign(a->children.size(),0.);
    a->info->rm.strategy[e5]=.7;a->info->rm.strategy[d5]=.3;
    const std::string stock_move="g1f3"; // A third eligible final move after purification/safety.
    s.actual=root->info;
    s.actual->rm.strategy.assign(root->children.size(),1./root->children.size());
    s.actual->utilities.assign(root->children.size(),-1.);
    s.actual->utilities[i4]=test==Case::leading?.1:.5;
    s.actual->utilities[id]=test==Case::leading?.5:test==Case::gap?-.5:.49;
    const auto leaders=s.utility_leaders();
    const std::string lead=uci(root->info->actions.at(leaders.first)), alternate=uci(root->info->actions.at(leaders.second));
    assert((lead==(test==Case::leading?"d2d4":"e2e4")) && stock_move!=lead && stock_move!=alternate);

    Group g;g.roots.emplace_back(root);g.prior=1.;g.chance={1.};g.reach=.5;
    s.groups.push_back(g);
    // Off-path reach must not dilute the current player's conditional utility.
    Group other;other.roots.emplace_back(s.leaf(root->board,{0,123}));other.chance={1.};other.reach=7.;
    s.groups.push_back(other);
    assert(s.actual_solver_mass(infinity)==.5);
    // A second on-path world without a legal history witness must still dilute it.
    auto unknown=s.leaf(a->children[d5]->board,{0,0});assert(!rc21::verified_history(*unknown));
    other.roots.front().node=unknown;other.reach=1.5;
    s.groups[1]=other;
    const auto catalog=s.work_catalog(lead,alternate,infinity);
    auto winner=s.leverage_pick(catalog,infinity);
    assert(catalog.size()==1 && std::abs(winner.weight-.25)<1.e-12);
    s.groups.pop_back();
    s.selector=std::make_shared<Info>(Identity{false,0},std::vector<Move>(1));
    s.update_reaches();
    if(test==Case::noReach) s.groups[0].reach=0.;
    root->fresh=false;a->fresh=false;b->fresh=false;
    s.rc21_draw=rng;s.rc21_stable.assign(root->children.size(),true);
    std::string selected;
    auto result=s.extra_work(mode,lead,alternate,61333,"fresh-origin",stock_move,
                             test==Case::expired?now()-1.:infinity,selected);
    auto& f=result.fields;
    assert(f.at("stockMove")==quote(stock_move));
    if(test==Case::expired){
        assert(f.at("complete")=="false" && f.at("reason")==quote("bank"));
        assert(f.at("move")==quote(stock_move) && f.at("published")=="0" && f.at("updates")=="0");
        return result;
    }
    assert(f.at("published")=="2" && f.at("updates")=="8" && f.at("complete")=="true");
    bool eligible=test==Case::strong || test==Case::leading || test==Case::missing;
    assert((f.at("directEligible")=="true")==eligible);
    assert((f.at("directUsed")=="true")==(eligible && mode=="paired"));
    assert(f.at("moveAValueBefore")!=f.at("moveBValueBefore") && f.count("moveAValueAfter") && f.count("moveBValueAfter"));
    if(eligible && mode=="paired") assert(f.at("resolvedAfter")=="[true,true]");
    if(test==Case::strong){
        assert(f.at("proposal").find("\"reply\":\"d7d5\"")!=std::string::npos);
        assert(std::abs(std::stod(f.at("leverage"))-.57)<1e-12);
    }
    if(test==Case::leading){
        assert(f.at("proposal").find("\"reply\":\"e7e5\"")!=std::string::npos);
        assert(std::abs(std::stod(f.at("headroom"))-1.95)<1e-12);
    }
    if(test==Case::missing) assert(f.at("shallowParentProxy")=="true" && std::abs(std::stod(f.at("headroom"))-.8)<1e-12);
    if(test==Case::saturated || test==Case::noReach) assert(f.at("leverage")=="0");
    return result;
}

int main() {
    initialize();
    for(auto test:{Case::strong,Case::gap,Case::saturated,Case::noReach,Case::leading,Case::missing,Case::expired}){
        auto a=run("paired",test),b=run("independent",test);
        if(test==Case::expired) continue;
        assert(a.fields.at("proposal")==b.fields.at("proposal"));
        if(a.fields.at("directEligible")=="false") {
            for(auto key:{"move","moveAValueAfter","moveBValueAfter","published","updates","resolvedAfter","evaluatorCallsAfter","siblings"})
                assert(a.fields.at(key)==b.fields.at(key));
        }
    }
    assert(!Search::leverage_qualifies(0.,0.));
    assert(Search::leverage_qualifies(.4,.4));
    std::cout<<"qualified RC22 utility leaders, raw reaches, reply headroom, matched work and stock fallback"<<std::endl;
}
