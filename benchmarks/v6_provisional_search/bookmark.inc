// Included inside namespace preview. Only immutable anchor boards and private packets enter.
class Bookmark {
    RNG rng;
    std::vector<State> anchor_states, parents;
    std::unordered_set<size_t> first_sample;
    std::unordered_map<size_t,size_t> swaps;
    std::vector<Packet> packets;
    std::unordered_set<State,Hash> children;
    size_t next_anchor=0, next_packet=0, next_parent=0;
    bool after_own=false;

    void start_batch() {
        next_packet=next_parent=0;
        after_own=false;
        auto size=anchor_states.size();
        while (next_anchor<size && parents.size()<64) {
            size_t i=next_anchor++;
            size_t j=std::uniform_int_distribution<size_t>(i,size-1)(rng);
            size_t value=swaps.count(j)?swaps.at(j):j;
            size_t replacement=swaps.count(i)?swaps.at(i):i;
            if (i!=j) swaps[j]=replacement;
            swaps.erase(i);
            if (!first_sample.count(value)) parents.push_back(anchor_states[value]);
        }
    }

    void finish_phase() {
        parents.assign(children.begin(),children.end());
        children.clear();
        if (parents.size()>parent_count) {
            std::vector<State> keep;
            for (auto i:sample_indices(parents.size(),parent_count,rng)) keep.push_back(parents[i]);
            parents.swap(keep);
        }
        next_parent=0;
        if (after_own) ++next_packet;
        after_own=!after_own;
    }

public:
    explicit Bookmark(uint64_t seed):rng(seed ^ 0xae35d7b8d9f7491bULL) {}
    void anchor(const Pool& source,const std::vector<size_t>& indices) {
        if (!anchor_states.empty()) throw std::runtime_error("Duplicate bookmark anchor");
        anchor_states=source.states;
        first_sample.insert(indices.begin(),indices.end());
    }
    void append(const Packet& packet) {
        if (packet.views.size()!=2 || packet.previous=="-" ||
            (!packets.empty() && packet.turn!=packets.back().turn+1))
            throw std::runtime_error("Nonconsecutive private packet");
        packets.push_back(packet);
    }

    // A batch can pause at any parent. New packets extend its target endpoint.
    // Return only boards justified through the latest actual move and both views.
    std::vector<State> catch_up(double stop) {
        while (now()<stop) {
            if (parents.empty()) {
                if (next_anchor==anchor_states.size()) return {};
                start_batch();
                if (parents.empty()) continue;
            }
            const auto& packet=packets.at(next_packet);
            const auto& view=packet.views[after_own?1:0];
            Evidence evidence(view,anchor_states.front().turn);
            Move actual=parse_move(packet.previous);
            while (next_parent<parents.size()) {
                if ((next_parent%8)==0 && now()>=stop) return {};
                const auto& board=parents[next_parent++];
                moves(board,board.turn,[&](Move m) {
                    if (!after_own && (actual.from!=m.from || actual.to!=m.to || actual.promotion!=m.promotion)) return;
                    State child=apply(board,m);
                    if (child.halfmove<100 && survived(child,board.turn) && evidence.matches(child)) children.insert(child);
                });
            }
            finish_phase();
            if (next_packet==packets.size() && !parents.empty()) {
                std::vector<State> result;
                result.swap(parents);
                return result;
            }
        }
        return {};
    }
    size_t visited() const { return next_anchor; }
    size_t anchor_size() const { return anchor_states.size(); }
};

