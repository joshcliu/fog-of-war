// One compatible history per retained board. Nodes are shared by siblings and
// freed when the last current board or pending continuation releases them.
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

type History = Option<Arc<Witness>>;

struct Witness {
    parent: History,
    action: u16,
    allocated: Arc<AtomicUsize>,
}

impl Drop for Witness {
    fn drop(&mut self) {
        self.allocated.fetch_sub(1, Ordering::Relaxed);
    }
}

struct WitnessStore {
    allocated: Arc<AtomicUsize>,
    limit: usize,
    refused: usize,
    peak: usize,
    outputs: BTreeMap<PackedPos, Arc<Witness>>,
}

impl WitnessStore {
    fn new(limit: usize) -> Self {
        Self { allocated: Arc::new(AtomicUsize::new(0)), limit, refused: 0, peak: 0,
               outputs: BTreeMap::new() }
    }
    fn link(&mut self, parent: History, action: u16) -> History {
        let live = self.allocated.load(Ordering::Relaxed);
        if live >= self.limit { self.refused += 1; return None; }
        self.allocated.fetch_add(1, Ordering::Relaxed);
        self.peak = self.peak.max(live + 1);
        Some(Arc::new(Witness { parent, action, allocated: self.allocated.clone() }))
    }
}
