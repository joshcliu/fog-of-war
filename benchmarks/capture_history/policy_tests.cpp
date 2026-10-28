#include "belief.cpp"
#include "adaptive.hpp"
using namespace obscuro;
void require(bool ok,const char* msg){if(!ok)throw std::runtime_error(msg);}
int main(){initialize();
 State initial=from_fen("3b2k1/8/8/8/8/1n3b2/8/3R3K b - - 0 10");
 Move own=parse_move("f3e2");State post=::apply(initial,own),after=::apply(post,parse_move("d1d8"));
 std::string first=observation(initial,false),before=observation(post,false),current=observation(after,false);
 Fallback guarded(false,5);guarded.capture_history.enabled=true;
 guarded.observe(first);guarded.record(own);guarded.observe(before);
 require(!guarded.capture_history.active,"Own observation produced inference");
 guarded.observe(current);
 require(guarded.capture_history.active&&guarded.capture_history.source==3&&guarded.capture_history.target==59&&guarded.capture_history.kind==3,"Rook capture not inferred");
 auto plain=guarded.scores(),scores=guarded.scores(true);require(plain.size()==scores.size(),"Legal set changed");
 auto [state,legal]=candidates(current,false,guarded.rights,before);bool safe=false;
 for(size_t i=0;i<plain.size();i++){
  require(uci(plain[i].first)==uci(scores[i].first),"Legal action changed");
  require(scores[i].second<=plain[i].second,"Guard added reward");
  require(scores[i].second==plain[i].second||std::abs(scores[i].second-plain[i].second+1000.)<1e-8,"Guard changed more than king penalty");
  safe=safe||!guarded.capture_history.king_threat(::apply(state,plain[i].first));
 }
 auto choice=guarded.choose();require(safe&&!guarded.capture_history.king_threat(::apply(state,choice)),"Guard missed available king escape");
 require(guarded.capture_history.last_choice_changed,"Synthetic tactical fixture did not change choice");
 // Validate mirrored white-side inference using the exact private symbols.
 auto mirror=[](std::string text){std::reverse(text.begin(),text.end());for(char& c:text){if(c>='a'&&c<='z')c=char(c-'a'+'A');else if(c>='A'&&c<='Z')c=char(c-'A'+'a');}return text;};
 CaptureHistory white(true);white.enabled=true;require(white.infer(mirror(before),mirror(current))&&white.target==4&&white.source==60,"White-side symmetry failed");
 CaptureHistory queen(false);std::string qb=before;qb[3]='Q';require(queen.infer(qb,current)&&queen.kind==4,"Queen inference failed");
 State qbefore=from_fen("3b2k1/8/8/Q7/8/1n6/8/7K w - - 0 10");
 State qafter=::apply(qbefore,parse_move("a5d8"));
 CaptureHistory diagonal(false),white_diagonal(true);
 auto qa=observation(qbefore,false),qz=observation(qafter,false);
 require(diagonal.infer(qa,qz)&&diagonal.source==32&&diagonal.target==59&&diagonal.kind==4,"Diagonal queen inference failed");
 require(white_diagonal.infer(mirror(qa),mirror(qz))&&white_diagonal.kind==4,"White queen symmetry failed");
 for(int fixture=0;fixture<7;fixture++){
  CaptureHistory h(false);std::string a=before,b=current;
  if(fixture==0)b[3]='?';
  if(fixture==1)a[59]='p';
  if(fixture==2)b[59]='R';
  if(fixture==3)a[3]='B';
  if(fixture==4)b[62]='?';
  if(fixture==5){a[11]='N';b[11]='N';}
  if(fixture==6){a[3]='-';a[2]='R';b[2]='-';}
  require(!h.infer(a,b),"Ambiguous or incompatible capture inferred");
 }
 Fallback no_record(false,5);no_record.capture_history.enabled=true;no_record.observe(before);no_record.observe(current);
 require(!no_record.capture_history.active,"Unphased observation inferred capture");
 Fallback missing(false,5);missing.capture_history.enabled=true;missing.observe(before);missing.record(own);missing.observe(current);
 require(!missing.capture_history.active,"Missing post-own observation accepted");
 CaptureHistory moved(false);require(!moved.infer(first,before),"Own move transition interpreted as enemy capture");
 std::string promote=before;promote[0]='q';require(!moved.infer(before,promote),"New own piece accepted");
 std::string castle=before;castle[62]='-';castle[60]='k';require(!moved.infer(before,castle),"Own king relocation accepted");
 auto observation_expiry=guarded.capture_history;
 observation_expiry.observe(current,current);require(!observation_expiry.active,"Inference survived an additional opponent observation");
 guarded.record(choice);require(!guarded.capture_history.active,"Inference survived own move");
 guarded.observe(current);require(!guarded.capture_history.active,"Inference survived another observation");
 Fallback off(false,5);off.observe(first);off.record(own);off.observe(before);off.observe(current);
 require(!off.capture_history.active&&!off.capture_history.enabled,"Default changed");
 auto baseline=off.scores();auto disabled=off.scores(true);
 for(size_t i=0;i<baseline.size();i++)require(baseline[i].second==disabled[i].second,"Disabled guard altered scores");
 std::cout<<"Capture history: private transition, symmetry, conservative rejection, legal-set parity, safe escape and TTL passed\n";
}
