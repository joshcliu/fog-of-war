#pragma once
namespace obscuro {
// One opponent transition, using only two private observations. Never retain
// the inferred piece across another move; this is not a replacement belief.
struct CaptureHistory {
    bool side,enabled=false,active=false,last_choice_changed=false;
    int phase=0,source=-1,target=-1,kind=-1;
    size_t inferences=0;
    explicit CaptureHistory(bool s):side(s){}
    bool own(char c)const{return std::string(side?"PNBRQK":"pnbrqk").find(c)!=std::string::npos;}
    bool enemy(char c)const{return std::string(side?"pnbrqk":"PNBRQK").find(c)!=std::string::npos;}
    void clear(){active=false;source=target=kind=-1;last_choice_changed=false;}
    void record(){if(!enabled)return;clear();phase=1;}
    bool infer(const std::string& before,const std::string& after){
        if(before.size()!=64||after.size()!=64)return false;
        int lost=-1,from=-1;
        for(int s=0;s<64;s++){
            if(own(after[s])&&after[s]!=before[s])return false;
            if(own(before[s])&&after[s]!=before[s]){if(lost>=0)return false;lost=s;}
            if(enemy(before[s])&&after[s]=='-'){if(from>=0)return false;from=s;}
        }
        if(lost<0||from<0||after[lost]!='?')return false;
        if(std::string("PpKk").find(before[lost])!=std::string::npos)return false;
        char capturer=before[from];int k=(capturer=='R'||capturer=='r')?3:(capturer=='Q'||capturer=='q')?4:-1;
        if(k<0)return false;
        for(int s=0;s<64;s++)if(s!=from&&s!=lost&&before[s]!='?'&&after[s]!='?'&&before[s]!=after[s])return false;
        int df=lost%8-from%8,dr=lost/8-from/8;
        if(!(df==0||dr==0||(k==4&&std::abs(df)==std::abs(dr))))return false;
        int sf=(df>0)-(df<0),sr=(dr>0)-(dr<0);
        for(int f=from%8+sf,r=from/8+sr;r*8+f!=lost;f+=sf,r+=sr)
            if(before[r*8+f]!='?'&&before[r*8+f]!='-')return false;
        source=from;target=lost;kind=k;active=true;return true;
    }
    void observe(const std::string& before,const std::string& after){
        if(!enabled)return;clear();
        int old=phase;phase=old==1?2:0;
        if(old==2&&infer(before,after))inferences++;
    }
    bool king_threat(const State& after)const{
        if(!active)return false;
        State threat=after;
        U destination=bit(target);
        if((threat.colors[0]|threat.colors[1])&destination)return false;
        threat.pieces[kind]|=destination;threat.colors[!side]|=destination;
        U king=threat.pieces[5]&threat.colors[side];
        return !king||attacked(threat,__builtin_ctzll(king),!side);
    }
};
}
