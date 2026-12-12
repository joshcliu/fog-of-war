struct AdmissionLimits {
    bool enabled=false, keep_tree=true;
    size_t seconds=0, boards=0; // zero means the inherited bank or memory limit alone
    AdmissionLimits() {
        const char* value=std::getenv("FOGITOS_CARRY_CUTOFFS");
        if(!value)return;
        std::istringstream input(value);
        std::string reuse,extra;
        if(!(input>>seconds>>boards>>reuse) || input>>extra ||
           (seconds!=0 && seconds!=4 && seconds!=16) ||
           (boards!=0 && boards!=256 && boards!=4096 && boards!=16384) ||
           (reuse!="carry" && reuse!="discard"))
            throw std::runtime_error("Invalid opening carry cutoff settings");
        enabled=true;
        keep_tree=reuse=="carry";
    }
};
const AdmissionLimits admission;
size_t eligible_old_paths=0, prior_compatible_boards=0;
bool board_limit_reached=false;
