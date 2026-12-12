"""Native changes applied to the verified Opponent Slip archive."""
from pathlib import Path
from benchmarks.opponent_slip.native import replace
from benchmarks.contextual_search.response import MIRROR, mirror

NAME = "Fogitos Visible Defense RC1"
ARCHIVE = "fogitos-visible-defense-rc1.zip"
LIB = "sources/misty/fow_rust/src/lib.rs"


def native(source):
    geometry = Path(__file__).with_name("geometry.rs").read_text()
    source = replace(source, "static SLIP_ENABLED:", """
mod visible_defense {
""" + geometry + """
}
static VISIBLE_ON: AtomicBool = AtomicBool::new(false);
static VISIBLE_MENUS: AtomicUsize = AtomicUsize::new(0);
static VISIBLE_FILTERED: AtomicUsize = AtomicUsize::new(0);
static VISIBLE_MISSING: AtomicUsize = AtomicUsize::new(0);

fn reply_mass(white: bool, mask: u64, pieces: &[u64], keys: &[u32]) -> PyResult<Vec<f64>> {
    let p = visible_defense::weights(white, mask, pieces, keys)
        .map_err(pyo3::exceptions::PyValueError::new_err)?;
    VISIBLE_MENUS.fetch_add(1, Ordering::Relaxed);
    if p.contains(&0.0) { VISIBLE_FILTERED.fetch_add(1, Ordering::Relaxed); }
    Ok(p)
}
static SLIP_ENABLED:""")
    source = replace(source, "    child_keys: Vec<u32>,", "    reply: Vec<f64>,\n    child_keys: Vec<u32>,")
    assert source.count("child_keys: Vec::new(),") == 5
    source = source.replace("child_keys: Vec::new(),", "reply: Vec::new(), child_keys: Vec::new(),")
    start = "        // Link children into the parent, keyed by global move identity"
    source = replace(source, start, """        if VISIBLE_ON.load(Ordering::Relaxed) && parent_to_move_white != perspective_white && !child_keys.is_empty() {
            let obs = obs_key_core_for_color(&prev_setup, parent_to_move_white, prev_ow, prev_ob, prev_kings,
                                              prev_ow, prev_ob, prev_kings);
            self.nodes[node_id as usize].reply = reply_mass(parent_to_move_white, obs.0, &obs.1, &child_keys)?;
        }
""" + start)
    source = replace(source, "        p.child_keys = keys;", "        p.reply.clear();\n        p.child_keys = keys;")
    start = "    #[staticmethod]\n    fn enable_opponent_slip()"
    source = replace(source, start, """    #[staticmethod]
    fn enable_visible_slip() {
        VISIBLE_ON.store(true, Ordering::Relaxed);
        SLIP_ENABLED.store(true, Ordering::Relaxed);
    }
    #[staticmethod]
    fn private_replies_enabled() -> bool { VISIBLE_ON.load(Ordering::Relaxed) }
    #[staticmethod]
    fn visible_counts() -> (usize,usize,usize) {
        (VISIBLE_MENUS.load(Ordering::Relaxed), VISIBLE_FILTERED.load(Ordering::Relaxed),
         VISIBLE_MISSING.load(Ordering::Relaxed))
    }
    fn set_private_reply(&mut self, id: u32, mask: u64, pieces: Vec<u64>) -> PyResult<()> {
        let n = self.nodes.get_mut(id as usize)
            .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("unknown private reply node"))?;
        n.reply = reply_mass(n.to_move_white, mask, &pieces, &n.child_keys)?;
        Ok(())
    }
    fn private_reply_at(&self, id: u32) -> PyResult<Vec<f64>> {
        self.nodes.get(id as usize).map(|n| n.reply.clone())
            .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("unknown private reply node"))
    }
""" + start)
    source = replace(source, "fn behavior(p: f64, choices: usize, slip: bool) -> f64 {\n    if slip { FREE_OPPONENT * p + (1. - FREE_OPPONENT) / choices as f64 } else { p }", """fn behavior(p: f64, node: &EqNode, i: usize, slip: bool) -> f64 {
    if !slip { return p; }
    let error_mass = if let Some(q) = node.reply.get(i) { *q } else {
        if i == 0 && VISIBLE_ON.load(Ordering::Relaxed) { VISIBLE_MISSING.fetch_add(1, Ordering::Relaxed); }
        return FREE_OPPONENT * p + (1. - FREE_OPPONENT) / node.child_keys.len() as f64;
    };
    FREE_OPPONENT * p + (1. - FREE_OPPONENT) * error_mass""")
    source = replace(source, "behavior(strategy[i], keys.len(), slip)", "behavior(strategy[i], node, i, slip)")
    return replace(source, "behavior(strategy[i], strategy.len(), slip_enabled", "behavior(strategy[i], node, i, slip_enabled")


def actor(source):
    source = replace(source, "EqEngine.enable_opponent_slip()", "EqEngine.enable_visible_slip()\n            self.visible_counts = EqEngine.visible_counts")
    source = replace(source, "before = self.slip_changed()", "before = self.slip_changed()\n            initial = self.visible_counts()")
    source = replace(source, '"uniformProbability": 0.125', '"errorProbability": 0.125')
    start = "            return move,row"
    return replace(source, start, """            row["visibleReplies"] = dict(zip(("menus", "filtered", "missing"),
                (end - start for end, start in zip(self.visible_counts(), initial))))
""" + start)
