// Counterfactual retained-versus-rebuilt search diagnostic. Only private
// observations and recorded own moves enter this process. No referee truth.
#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;

int main(int argc,char** argv){
 initialize();
 try{
  if(argc!=2)throw std::runtime_error("engine path required");
  int side,reset;double remaining;uint64_t seed;
  std::cin>>side>>remaining>>seed>>reset;
  if(reset!=0&&reset!=1)throw std::runtime_error("reset must be0 or1");
  Pool belief(side,1000000);Recall recall;Hist history=0;RNG rng(seed);
  std::vector<std::unique_ptr<Evaluator>> eval;
  for(int i=0;i<2;i++)eval.push_back(std::make_unique<Evaluator>(argv[1]));
  auto search=std::make_unique<Search>(side,recall,eval,rng,256);
  std::string line,prefix="[";bool first_prefix=true;std::getline(std::cin,line);
  while(std::getline(std::cin,line)){
   if(line.rfind("observe ",0)==0){
    observe_pool(belief,line.substr(8));history=recall.append(history,"o:"+line.substr(8));
   }else if(line.rfind("move ",0)==0){
    // Fixed-work prefix is identical in both arms; actual recorded move, not
    // this counterfactual suggestion, advances the prescribed private history.
    auto result=search->solve(belief,history,1.,32,false);
    auto metrics=result.second;metrics.text("suggested",uci(result.first));
    for(auto it=metrics.fields.begin();it!=metrics.fields.end();){
     if(it->first.find("Seconds")!=std::string::npos)it=metrics.fields.erase(it);else++it;
    }
    if(!first_prefix)prefix+=",";first_prefix=false;prefix+=metrics.json();
    move_pool(belief,line.substr(5));history=recall.append(history,"a:"+line.substr(5));
   }else if(line=="solve"){
    if(reset)search=std::make_unique<Search>(side,recall,eval,rng,256);
    double reserve=std::min(.35,std::max(.015,remaining*.15));
    double turn=std::min(std::max(0.,remaining-reserve),2.+remaining/35.);
    double effective=std::min(1.,.5*turn),end=now()+turn-.03;
    for(auto& e:eval)e->timeout=.3;
    auto [chosen,m]=search->solve(belief,history,effective,0,true,end);
    m.text("move",uci(chosen));m.flag("resetAtTarget",reset);m.fields["prefix"]=prefix+"]";
    Metrics risks,raw,utility;std::map<std::string,double> board_weights;std::map<std::string,size_t> board_counts;
    double mass=0;std::string roots="[";bool first=true;
    for(auto& g:search->groups)for(size_t i=0;i<g.roots.size();i++){
     auto& r=g.roots[i];if(r.node->histories[side]!=history)continue;
     std::string fen=to_fen(r.node->board);double weight=g.reach*g.chance[i];
     board_weights[fen]+=weight;board_counts[fen]++;mass+=weight;
     Metrics entry;entry.text("fen",fen);entry.set("weight",weight);entry.set("alternate",g.alt);entry.set("groupValue",g.value);
     if(!first)roots+=",";first=false;roots+=entry.json();
    }
    for(size_t a=0;a<search->actual->actions.size();a++){
     auto action=search->actual->actions[a];double loss=0;
     for(auto& state:belief.states){auto child=::apply(state,action);U king=child.pieces[5]&child.colors[side];
      loss+=!king||attacked(child,__builtin_ctzll(king),!side);}
     risks.set(uci(action),loss/belief.states.size());raw.set(uci(action),search->actual->rm.strategy[a]);
     utility.set(uci(action),search->actual->utilities[a]);
    }
    Metrics counts,weights;
    for(auto& [fen,count]:board_counts){counts.set(fen,count);weights.set(fen,mass?board_weights[fen]/mass:0);}
    m.set("distinctRootBoards",board_counts.size());m.fields["rootBoardMultiplicity"]=counts.json();
    m.fields["rootBoardWeights"]=weights.json();m.fields["rootAudit"]=roots+"]";
    m.fields["uniformBeliefImmediateLoss"]=risks.json();m.fields["rawStrategy"]=raw.json();m.fields["utilities"]=utility.json();
    std::cout<<m.json()<<std::endl;
   }else if(!line.empty())throw std::runtime_error("invalid private command");
  }
 }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
}
