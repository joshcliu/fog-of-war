// This between-message laboratory hook runs on already-forked children only.
if (line.rfind("LABSEED ", 0) == 0) {
    const uint64_t requested = std::stoull(line.substr(8));
    RNG streams(requested);
    fallback.rng.seed(streams());
    if (bot) {
        bot->rng.seed(streams());  // shared by Search and its expansion workers
        bot->sampling.seed(streams());
        bot->safety.seed(streams());
        bot->caution.seed(streams());
        bot->fallback.rng.seed(streams());
        bot->recovery.rng.seed(streams());
        bot->model.rng.seed(streams());
        if (bot->spare) bot->spare->cursor.rng.seed(streams());
    }
    // Retain overflow ranks, DFS indexes, model weights, caches, histories,
    // captured boards and the carried search. No observation crosses seats.
    auto sample = bot ? bot->rng : fallback.rng;
    std::cout << "{\"seed\":" << requested << ",\"preview\":\"" << sample()
              << "\",\"role\":\"" << role << "\"}" << std::endl;
    continue;
}
