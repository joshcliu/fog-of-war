#include "decoys.inc"
int main(){
    initialize();
    std::cout<<std::setprecision(15);
    State parent,actual;
    Move offered{};
    std::string line;
    for(;;){
        if(!std::getline(std::cin,line))break;
        std::istringstream tokens(line);
        actual=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        bool seen=false;
        std::string next;
        while(tokens>>next){
            const Move reply=parse_move(next);
            if(seen && ply(actual)/2+1>=5) {
                const auto scored=decoys::forecast(parent,offered);
                if(!scored.raw.empty()){
                    const auto menu=actions(actual);double raw=0,adjusted=0;int truth=-1;
                    for(size_t j=0;j<menu.size();++j){
                        if(scored.blind[j]) {raw+=scored.raw[j];adjusted+=scored.adjusted[j];}
                        if(uci(menu[j])==next)truth=scored.blind[j];
                    }
                    if(truth<0)return 1;
                    std::cout<<ply(actual)<<' '<<scored.aliases<<' '<<raw<<' '<<adjusted<<' '<<truth<<'\n';
                }
            }
            parent=actual;offered=reply;actual=::apply(parent,reply);seen=true;
        }
        std::cout<<"end\n";
    }
}
