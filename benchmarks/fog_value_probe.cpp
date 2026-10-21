// Offline feature/SF extraction, with the same evaluator used by the live bot.
#include "../native/belief.cpp"
#include "../native/runtime.hpp"
using namespace obscuro;
int main(int argc,char** argv) {
    try {
        if(argc!=2)throw std::runtime_error("Usage: fog_value_probe STOCKFISH");
        initialize();Evaluator evaluator(argv[1]);std::string line;
        while(std::getline(std::cin,line)) {
            size_t split=line.find('\t');
            if(split==std::string::npos)throw std::runtime_error("Expected parent FEN, tab, move");
            State parent=from_fen(line.substr(0,split));Move move=parse_move(line.substr(split+1));
            auto legal=actions(parent);
            if(std::none_of(legal.begin(),legal.end(),[&](Move m){return uci(m)==uci(move);}))
                throw std::runtime_error("Illegal probe move");
            State child=::apply(parent,move);Metrics m;
            if(auto t=terminal(child)) {m.flag("terminal",true);m.set("sf",*t);}
            else {
                auto values=evaluator.children(parent,{move},{child},now()+10.);
                auto f=fog_features(child,values[0]);
                m.flag("terminal",false);m.set("sf",values[0]);
                m.fields["features"]=array_json(Vec(f.begin(),f.end()));
            }
            m.text("childFen",to_fen(child));std::cout<<m.json()<<'\n';
        }
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
