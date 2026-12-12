"""Recover an explicitly scored Stockfish terminal child of a fog-legal castle."""
import hashlib
from pathlib import Path
import sys

def install(native):
    runtime=native/'runtime.hpp'
    adaptive=native/'adaptive.hpp'
    if any(p.is_symlink() or p.stat().st_nlink!=1 for p in (runtime,adaptive)):
        raise ValueError('A private, independent source copy is required')
    text=runtime.read_text()
    a=text.index('    std::map<std::string,double> analyse(')
    b=text.index('\npublic:',a)
    part=text[a:b]
    repl=[
        ('analyse(State state,int multipv,double deadline) {',
         'analyse(State state,int multipv,double deadline, std::optional<double>* terminal_leaf=nullptr) {\n        if(terminal_leaf)terminal_leaf->reset();'),
        ('            std::map<std::string,double> scores;',
         '            std::map<std::string,double> scores;\n            std::optional<double> last_no_pv;\n            bool no_legal_root=false;'),
        ('                if(line.rfind("bestmove ",0)==0)break;',
         '''                if(line.rfind("bestmove ",0)==0){
                    std::istringstream response(line);
                    std::string label, move;
                    response>>label>>move;
                    no_legal_root=move=="(none)"||move=="0000";
                    break;
                }'''),
        ('std::string kind;int v;in>>kind>>v;',
         'std::string kind;int v;if(!(in>>kind>>v))break;'),
        ('                if(score&&!move.empty())scores[move]=std::tanh(*score*(state.turn?1:-1)/600.);',
         '''                if(score){
                    const double white_value=std::tanh(*score*(state.turn?1:-1)/600.);
                    if(!move.empty())scores[move]=white_value;
                    else if(terminal_leaf)last_no_pv=white_value;
                }'''),
        ('            }return scores;', '''            }
            if(terminal_leaf&&no_legal_root&&scores.empty()&&last_no_pv)
                *terminal_leaf=last_no_pv;
            return scores;''')]
    def apply(data,changes):
        for before,after in changes:
            if data.count(before)!=1:raise ValueError(('Unknown native implementation',before))
            data=data.replace(before,after)
        return data
    text=text[:a]+apply(part,repl)+text[b:]
    text=apply(text,[
      ('    uint64_t calls=0,castle_fallbacks=0;', '''    uint64_t calls=0,castle_fallbacks=0,castle_terminal_leaves=0;
    bool repair_castle_leaf=[](){
        const char* flag=std::getenv("FOW_CASTLE_NO_PV");
        return flag&&std::string(flag)=="1";
    }();'''),
      ('''                auto scores=analyse(children_[i],1,deadline);castle_fallbacks++;
                if(scores.empty())throw std::runtime_error("Empty castling evaluation");
                found[text]=scores.begin()->second;''',
       '''                std::optional<double> terminal_leaf;
                auto scores=analyse(children_[i],1,deadline,repair_castle_leaf?&terminal_leaf:nullptr);
                castle_fallbacks++;
                if(!scores.empty())found[text]=scores.begin()->second;
                else if(terminal_leaf){
                    // Orthodox terminality supplies a leaf score; FoW play may continue.
                    found[text]=*terminal_leaf;++castle_terminal_leaves;
                }else throw std::runtime_error("Empty castling evaluation");''')])
    metric='        last_metrics.set("stockfishCalls",calls);last_metrics.set("castlingEvalFallbacks",castles);'
    text2=apply(adaptive.read_text(),[(metric,metric+'''
        uint64_t repaired_castles=0;
        for(auto& evaluator:evaluators)repaired_castles+=evaluator->castle_terminal_leaves;
        if(repaired_castles)last_metrics.set("castlingTerminalLeafScores",repaired_castles);''')])
    runtime.write_text(text);adaptive.write_text(text2)

if __name__=='__main__':install(Path(sys.argv[1]))
