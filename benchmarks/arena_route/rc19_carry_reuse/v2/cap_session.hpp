// Diagnostic process only; parse the selected case's per-view receipt once.
struct CapSession {
    bool active=std::getenv("FOW_CARRY_BENCH")!=nullptr;
    bool check=std::getenv("FOW_CAP_WITNESS")!=nullptr;
    std::vector<std::array<size_t,3>> caps;
    size_t cursor=0;
    bool scripted=false;
    CapSession(){
        const char* path=std::getenv("FOW_CAP_SCHEDULE");
        if(!active||!path)return;
        scripted=true;
        std::ifstream input(path);
        if(!input)throw std::runtime_error("cannot open per-observation caps");
        size_t seq,view,cap;
        while(input>>seq>>view>>cap)caps.push_back({seq,view,cap});
        if(!input.eof()||caps.empty())throw std::runtime_error("invalid cap schedule");
    }
    size_t capacity(size_t seq,size_t view,size_t normal,size_t maximum){
        if(!scripted)return normal;
        if(cursor>=caps.size())throw std::runtime_error("cap schedule exhausted");
        auto r=caps.at(cursor++);
        if(r[0]!=seq||r[1]!=view||!r[2]||r[2]>maximum)throw std::runtime_error("misaligned observation cap");
        return r[2];
    }
    static void add(uint64_t& h,uint64_t word){h^=word;h*=1099511628211ULL;}
    std::string witness(const Pool& pool)const{
        if(!check)return "-";
        uint64_t boards=1469598103934665603ULL,weights=1469598103934665603ULL;
        add(boards,pool.states.size());add(weights,pool.weights.size());
        for(const auto& s:pool.states)add(boards,Hash{}(s));
        for(float w:pool.weights){uint32_t word;std::memcpy(&word,&w,sizeof(word));add(weights,word);}
        return std::to_string(boards)+"/"+std::to_string(weights);
    }
};
