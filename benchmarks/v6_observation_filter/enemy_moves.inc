if (enemy) {
    const U before_enemy = s.colors[s.turn] & evidence.known;
    const U after_enemy = evidence.colors[s.turn];
    const U vacated = before_enemy & ~after_enemy;
    const U arrived = after_enemy & ~before_enemy;
    const U victim = s.colors[pool.side] & ~evidence.ours;

    moves(s, s.turn, [&](Move m) {
        const U origin = bit(m.from), destination = bit(m.to);
        // Castling relocates two pieces. En passant removes a third-square
        // victim. Send both through the unmodified acceptance checks.
        const bool special = ((s.pieces[5] & origin) && std::abs(m.to - m.from) == 2)
            || ((s.pieces[0] & origin) && m.to == s.ep);
        if (!special && ((vacated & ~origin) || (arrived & ~destination)
                         || victim != (destination & s.colors[pool.side]))) {
            ++skipped;
            if ((++pool.generated & 4095) == 0 && seconds > 0
                && std::chrono::duration<double>(Clock::now() - start).count() > seconds)
                throw std::runtime_error("deadline");
            return;
        }
        add(apply(s, m), true, !pool.side);
    });
}
