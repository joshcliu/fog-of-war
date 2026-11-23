#include "features.hpp"
int main(){
    initialize();std::cout<<std::setprecision(15);
    std::string line;
    while(std::getline(std::cin,line)){
        State parent,board=from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1");
        std::istringstream stream(line);std::string next;Move move{};
        while(stream>>next){
            if(ply(board)/2+1>=5) {
                const auto row=response_model::describe(parent,move,board);
                if(row.eligible){
                    const auto menu=actions(board);
                    int label=-1;
                    for(size_t j=0;j<menu.size();++j)if(uci(menu[j])==next)label=int(row.blind[j]);
                    if(label<0)return 1;
                    std::cout<<ply(board)<<" "<<label;
                    for(double x:row.features)std::cout<<" "<<x;
                    std::cout<<"\n";
                }
            }
            parent=board;move=parse_move(next);board=::apply(parent,move);
        }
        std::cout<<"end\n";
    }
}
