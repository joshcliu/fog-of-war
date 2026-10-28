#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
int main(){initialize();try{
 int side;std::cin>>side;std::string line;std::getline(std::cin,line);
 Fallback bot(side,798061);bot.capture_history.enabled=true;
 while(std::getline(std::cin,line)){
  if(line.rfind("observe ",0)==0)bot.observe(line.substr(8));
  else if(line.rfind("move ",0)==0)bot.record(parse_move(line.substr(5)));
  else if(line=="solve"){
   auto plain=bot.scores(),guarded=bot.scores(true);auto chosen=bot.choose();
   auto [state,legal]=candidates(bot.current,side,bot.rights,bot.previous);
   Metrics row;row.flag("inferred",bot.capture_history.active);row.set("source",bot.capture_history.source);
   row.set("target",bot.capture_history.target);row.set("kind",bot.capture_history.kind);
   row.flag("changed",bot.capture_history.last_choice_changed);row.text("move",uci(chosen));
   bool same=plain.size()==guarded.size(),safe=false;
   for(size_t i=0;i<plain.size();i++){
    same=same&&uci(plain[i].first)==uci(guarded[i].first);
    if(!bot.capture_history.king_threat(::apply(state,plain[i].first)))safe=true;
   }
   row.flag("sameLegalActions",same);row.flag("safeActionExists",safe);
   row.flag("chosenThreat",bot.capture_history.king_threat(::apply(state,chosen)));
   std::cout<<row.json()<<std::endl;
  }else if(!line.empty())throw std::runtime_error("Bad private command");
 }
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
