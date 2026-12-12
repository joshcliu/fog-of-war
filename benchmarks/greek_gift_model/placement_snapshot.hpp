// Rebuild a private inference worker on each side of a laboratory process fork.
// Only the core search tree is copied by the OS. No two branches share a model socket.
namespace lab {
struct PlacementImage {
    bool enabled = false;
    std::vector<std::string> events;
    std::vector<Placement> probes;
    Vec expected;

    PlacementImage(std::unique_ptr<PlacementClient>& client, Agent* agent) {
        enabled = bool(client);
        if (!enabled) return;
        if (!agent || client->events.empty()) throw std::runtime_error("missing private history at fork");
        events = client->events;
        probes.push_back(Placement{});
        for (const auto& board : agent->belief.states) {
            auto placement = enemy_placement(board, agent->side);
            if (std::find(probes.begin(), probes.end(), placement) == probes.end()) probes.push_back(placement);
            if (probes.size() == 4) break;
        }
        expected = client->evaluate(probes, now() + 10.);
        agent->search->sampler_client = nullptr;
        client.reset();
    }

    void restore(std::unique_ptr<PlacementClient>& client, Agent* agent) const {
        if (!enabled) return;
        client = std::make_unique<PlacementClient>(agent->side);
        client->events = events;
        auto actual = client->evaluate(probes, now() + 10.);
        if (actual != expected) throw std::runtime_error("private model scores changed on snapshot");
        agent->search->sampler_client = client.get();
    }
};
}
