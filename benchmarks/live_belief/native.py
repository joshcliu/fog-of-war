"""Opt-in survival conditioning in the deployed bounded enumerator."""
from benchmarks.opponent_slip.native import replace

PATH = "sources/misty/fow_rust/src/bounded.rs"


def changed(source):
    source = replace(source,"    white: bool, capacity: usize, seed: u64, events: Vec<Event>,",
        "    white: bool, capacity: usize, seed: u64, events: Vec<Event>,\n    require_live: bool, excluded_own: u64, excluded_opponent: u64,")
    source = replace(source,"    #[new]\n    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64)",
        "    #[new]\n    #[pyo3(signature = (fens, white, capacity, seed, require_live=false))]\n    fn new(fens: Vec<String>, white: bool, capacity: usize, seed: u64, require_live: bool)")
    source = replace(source,"Self{white,capacity,seed,events:", "Self{white,capacity,seed,require_live,excluded_own:0,excluded_opponent:0,events:")
    source = replace(source,"        for f in fens {s.add_output(pack(&parse_fen_lenient(&f)?));} Ok(s)", """        for f in fens {
            let setup = parse_fen_lenient(&f)?;
            if !require_live || Self::royally_live(&setup) { s.add_output(pack(&setup)); }
        }
        Ok(s)""")
    start = "    fn rank(&self, p: &PackedPos)"
    source = replace(source,start,"""    // The referee adjudicates a capturable king before it asks for the next move.
    // This answers only the royal terminal question, without guessing repetition or
    // a halfmove clock from a packed position.
    fn royally_live(setup: &Setup) -> bool {
        let actor = setup.turn;
        if setup.board.king_of(actor).is_none() { return false; }
        match setup.board.king_of(!actor) {
            Some(king) => !is_square_attacked(&setup.board, king, actor, setup.board.occupied()),
            None => false,
        }
    }
"""+start)
    start = "            if compatible {\n                if endpoint+1==self.events.len()"
    source = replace(source,start,"""            if compatible {
                if self.require_live && !Self::royally_live(&next) {
                    if ev.own { self.excluded_own += 1; } else { self.excluded_opponent += 1; }
                    continue;
                }
                if endpoint+1==self.events.len()""")
    return replace(source,"    fn scheduling_stats(&self)", "    fn live_exclusions(&self) -> (u64,u64) { (self.excluded_own, self.excluded_opponent) }\n    fn scheduling_stats(&self)")


def controller(source):
    # This release consumes the observation queue at the next move request.
    old = "fow_rust.BoundedBelief(initial_fens or [chess.STARTING_FEN],side,capacity,seed)"
    return replace(source,old,old[:-1]+",True)")
