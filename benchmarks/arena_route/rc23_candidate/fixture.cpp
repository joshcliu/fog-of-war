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
    const std::string stock_move="e2e4", alternate="d2d4";
    s.actual=root->info;
    const size_t third=index(root,"g1f3");
    auto& raw=s.actual->rm.strategy;
    auto& played=s.rc23_submission_policy;
    raw.assign(root->children.size(),0.);
    raw[i4]=.40;raw[id]=.35;raw[third]=.25;
    std::vector<bool> stable(raw.size(),true);
    played=purified(raw,stable,false);
    const auto pair=s.policy_pair(stock_move);
    assert(pair.stock==i4 && pair.rival==id && pair.tie_used_raw && played[id]==0.);
    // An out-of-policy stock commitment (e.g., a king safety override)
    // still anchors the pair and can compete against the policy leader.
    auto overridden=s.policy_pair("a2a3");
    assert(overridden.stock==index(root,"a2a3") && overridden.rival==i4);
    s.actual->utilities.assign(root->children.size(),-1.);
    s.actual->utilities[third]=.9;     // This utility leader is not part of the test pair.
    s.actual->utilities[i4]=test==Case::leading?.1:.5;
    s.actual->utilities[id]=test==Case::leading?.5:test==Case::gap?-.5:.49;
    const bool stock_leads=s.actual->utilities[i4]>=s.actual->utilities[id];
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
    const auto catalog=s.work_catalog(stock_move,alternate,infinity);
    auto winner=s.leverage_pick(catalog,stock_leads,infinity);
    assert(catalog.size()==1 && std::abs(winner.weight-.25)<1.e-12);
    s.groups.pop_back();
    s.selector=std::make_shared<Info>(Identity{false,0},std::vector<Move>(1));
    s.update_reaches();
    if(test==Case::noReach) s.groups[0].reach=0.;
    root->fresh=false;a->fresh=false;b->fresh=false;
    s.rc21_draw=rng;s.rc21_stable.assign(root->children.size(),true);
    std::string selected;
    auto result=s.extra_work(mode,stock_move,alternate,61333,"fresh-origin",stock_move,
                             test==Case::expired?now()-1.:infinity,selected);
    auto& f=result.fields;
    assert(f.at("stockMove")==quote(stock_move));
    assert((f.at("stockUtilityLeads")=="true")==stock_leads);
    assert(f.at("policyTieUsedRaw")=="true" && f.at("purifiedABefore")=="1" && f.at("purifiedBBefore")=="0");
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

static void selection_cases() {
    Recall recall;
    RNG rng(417);
    std::vector<std::unique_ptr<Evaluator>> engines;
    engines.emplace_back(std::make_unique<Evaluator>("",true));
    Search s(true,recall,engines,rng);
    auto root=s.leaf(from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"),{0,0});
    assert(s.expand(root,*engines.front()));
    s.actual=root->info;
    const size_t a=index(root,"e2e4"), b=index(root,"d2d4"), c=index(root,"g1f3");
    auto& raw=s.actual->rm.strategy;
    auto& p=s.rc23_submission_policy;
    const size_t n=raw.size();
    std::vector<bool> stable(n,true);
    raw.assign(n,0.);raw[a]=.4;raw[b]=.3;raw[c]=.3;
    p=purified(raw,stable,false);
    assert(s.policy_pair("e2e4").rival==b); // exact positive tie broken lexically
    raw[a]=.5;raw[b]=.3;raw[c]=.2;stable[b]=false;
    p=purified(raw,stable,true);
    assert(p[c]>0. && p[b]==0. && s.policy_pair("e2e4").rival==c); // purified outranks raw
    assert(s.policy_pair("g1f3").rival==a); // nonmodal draw chooses its most probable rival
    raw.assign(n,0.);raw[a]=1.;p=purified(raw,stable,false);
    auto single=s.policy_pair("e2e4");
    assert(single.rival==n);
    rc21::Audit audit;
    audit.inspect({},s.actual,true,single.stock,single.rival);
    assert(audit.searched && audit.alternative.empty() && audit.mismatches==0);
}

int main() {
    initialize();
    selection_cases();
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
    std::cout<<"qualified RC23 stock policy competitor, utility direction, raw reaches, matched work and stock fallback"<<std::endl;
}
