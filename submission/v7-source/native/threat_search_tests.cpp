// Isolated deterministic checks for the optional threat expansion policy.
#include "belief.cpp"
#include "search.hpp"
using namespace obscuro;
namespace {
void require(bool condition,const char* message){if(!condition)throw std::runtime_error(message);}
void near(double a,double b){require(std::abs(a-b)<1e-12,"Threat numeric mismatch");}
State reversed(const State& input) {
    State output;output.turn=!input.turn;output.halfmove=input.halfmove;output.fullmove=input.fullmove;
    for(int square=0;square<64;square++)if(input.occupied()&bit(square))
        output.put(63-square,input.kind(square),!(input.colors[true]&bit(square)));
    return output;
}
double score(const State& board,const char* text) {
    return threat_transition(threat_position(board),threat_position(::apply(board,parse_move(text))));
}
size_t action_index(const Info& info,const std::string& text) {
    for(size_t i=0;i<info.actions.size();i++)if(uci(info.actions[i])==text)return i;
    throw std::runtime_error("Fixture action missing: "+text);
}
std::vector<std::unique_ptr<Evaluator>> engines() {
    std::vector<std::unique_ptr<Evaluator>> result;result.push_back(std::make_unique<Evaluator>("",true));return result;
}
void signals() {
    // Moving the outer bishop leaves exactly one pawn between the hidden rook
    // and our king. The same move with the rook on a7 creates no king threat.
    auto dangerous=from_fen("4r2k/8/8/8/4B3/8/4P3/4K3 w - - 0 1");
    auto harmless=from_fen("7k/r7/8/8/4B3/8/4P3/4K3 w - - 0 1");
    require(observation(dangerous,true)==observation(harmless,true),"Latent rook fixture leaks the rook");
    require(score(dangerous,"e4d3")>0,"Shield removal did not get priority");
    near(score(harmless,"e4d3"),0.);
    auto mirrored=reversed(dangerous),quiet_mirror=reversed(harmless);
    near(score(mirrored,"d5e6"),score(dangerous,"e4d3"));
    near(score(quiet_mirror,"d5e6"),0.);
    // Offensive line opening receives the same treatment as king defense.
    auto offense=from_fen("7k/7p/8/8/7B/8/8/K6R w - - 0 1");
    require(score(offense,"h4g3")>0,"Offensive line opening missed");
    // A king relocation into a screened rook file matters. A remote, quiet
    // king relocation does not consume the tactical allocation.
    auto king_line=from_fen("3r3k/3p4/8/8/8/8/8/4K3 w - - 0 1");
    auto quiet=from_fen("7k/8/8/8/8/8/8/4K3 w - - 0 1");
    require(score(king_line,"e1d1")>0,"King relocation toward latent line missed");
    near(score(quiet,"e1d1"),0.);
    // Existing pressure alone is insufficient: a remote pawn push changes no
    // king-zone attacks or screened line.
    auto unchanged=from_fen("4r2k/8/8/8/8/8/P3P3/4K3 w - - 0 1");
    near(score(unchanged,"a2a3"),0.);
}
void shared_information() {
    auto a=from_fen("4r2k/8/8/8/4B3/8/4P3/4K3 w - - 0 1");
    auto b=from_fen("7k/r7/8/8/4B3/8/4P3/4K3 w - - 0 1");
    Recall recall;RNG rng(17);auto eval=engines();Search search(true,recall,eval,rng);search.threat_search=true;
    Hist ours=recall.append(0,"o:"+observation(a,true));
    auto first=search.leaf(a,{recall.append(0,"opponent A"),ours});
    auto second=search.leaf(b,{recall.append(0,"opponent B"),ours});
    require(search.expand(first,*eval[0])&&search.expand(second,*eval[0]),"Fixture expansion failed");
    require(first->info==second->info,"Indistinguishable histories did not share Info");
    auto index=action_index(*first->info,"e4d3");
    require(first->threats->scores[index]>second->threats->scores[index],"Fixture needs distinct latent risk");
    auto p=first->info->threats->distribution(),q=second->info->threats->distribution();
    require(p&&q&&*p==*q,"Exploration selected action from the sampled hidden board");
    require(first->info->threats->represented.size()==2,"Shared priorities omitted a hypothesis");
    auto sum=first->info->threats->sum;
    auto duplicate=search.leaf(a,first->histories);search.expand(duplicate,*eval[0]);
    require(first->info->threats->sum==sum,"Duplicate carried world multiplied its vote");
    // Rebuilding over retained boards alone must drop stale scores. This is the
    // same accumulator operation used by construct's retained-tree register.
    ThreatAggregate retained(first->info->actions.size());retained.add(b,second->threats->scores);
    near(retained.sum[index],0.);require(retained.represented.size()==1,"Retention reset retained stale boards");
    auto immediate=from_fen("4r2k/8/8/8/8/8/4B3/4K3 w - - 0 1");
    auto root=search.leaf(immediate,{101,102});search.expand(root,*eval[0]);
    auto exposed=action_index(*root->info,"e2d3");
    require(root->children[exposed]->terminal,"Immediate exposed king must be terminal");
    near(root->threats->scores[exposed],0.);
}
void schedule_and_search() {
    size_t selected[2]={0,0};
    for(uint64_t attempt=0;attempt<80;attempt++)selected[attempt%2]+=threat_attempt(attempt);
    require(selected[0]==10&&selected[1]==10,"Tactical schedule is not balanced one-quarter");
    Pool belief(true,10000);belief.states={from_fen("4r2k/8/8/8/4B3/8/4P3/4K3 w - - 0 1")};
    Recall recall;RNG rng(42);auto eval=engines();Search search(true,recall,eval,rng,1);search.threat_search=true;
    Hist history=recall.append(0,"o:"+observation(belief.states[0],true));
    auto result=search.solve(belief,history,.01,32,false);
    require(search.threat_attempts==16,"Fixed-work quarter allocation changed");
    require(search.threat_choices>0&&search.threat_choices<=search.threat_attempts,"At most one branch must be biased per tactical traversal");
    require(search.threat_expansions>0&&search.threat_expansions<=search.threat_choices,"No successful threat-priority expansion");
    require(result.second.fields.count("threatPriorityTerminalChildren"),"Threat mechanism metrics absent");
    require(search.threat_terminals==search.threat_wins+search.threat_losses+search.threat_draws,"Terminal signs do not partition discoveries");
    require(search.threat_max_depth>0,"No deeper expansion was recorded");
    require(result.second.fields.count("threatPriorityWinningTerminalChildren")&&
            result.second.fields.count("threatPriorityLosingTerminalChildren")&&
            result.second.fields.count("threatPriorityDrawTerminalChildren"),"Terminal outcome metrics absent");
    // Disabled mode does not allocate descriptors, aggregates, or consume
    // tactical decisions; the usual final policy remains untouched.
    Recall ordinary_recall;RNG ordinary_rng(42);auto ordinary_eval=engines();Search ordinary(true,ordinary_recall,ordinary_eval,ordinary_rng,1);
    auto regular=ordinary.leaf(belief.states[0],{1,2});ordinary.expand(regular,*ordinary_eval[0]);
    require(!regular->threats&&!regular->info->threats,"Default search allocated threat machinery");
    for(auto& child:regular->children)require(!child->threats,"Default child allocated a threat descriptor");
}
}
int main(){initialize();signals();shared_information();schedule_and_search();std::cout<<"Threat expansion checks passed\n";}
