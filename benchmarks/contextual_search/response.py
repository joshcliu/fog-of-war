"""Extend the frozen two-type solver with a private distribution at each opponent node."""
from pathlib import Path
import math

from benchmarks.opponent_slip.native import replace

NAME = "Fogitos Private Replies RC1"
MIRROR = "correctness/source/src/fow_chess/cfr/gt_cfr.py"


def native(source, head):
    weights = head["weights"]
    assert head["alphabet"] == "PNBRQKpnbrqk?-#" and len(weights) == 1620 and all(map(math.isfinite, weights))
    extra = Path(__file__).with_name("response.rs").read_text()
    extra = replace(extra, "CONTEXT_WEIGHTS", ", ".join(format(v, ".17e") for v in weights))
    source = replace(source, "fn modeled_strategy(", extra + "\nfn modeled_strategy(")
    source = replace(source, "    child_keys: Vec<u32>,", "    reply: Vec<f64>,\n    child_keys: Vec<u32>,")
    assert source.count("child_keys: Vec::new(),") == 5
    source = source.replace("child_keys: Vec::new(),", "reply: Vec::new(), child_keys: Vec::new(),")
    source = replace(source, "modeled_strategy(keys, node.to_move_white)", "response_for(node)")
    source = replace(source, "modeled_strategy(&node.child_keys, node.to_move_white) };", "response_for(node) };")
    entry = "        // Link children into the parent, keyed by global move identity"
    source = replace(source, entry, """        if CONTEXT_ON.load(Ordering::Relaxed) && parent_to_move_white != perspective_white && !child_keys.is_empty() {
            let key = obs_key_core_for_color(&prev_setup, parent_to_move_white, prev_ow, prev_ob, prev_kings,
                                               prev_ow, prev_ob, prev_kings);
            self.nodes[node_id as usize].reply = private_response(parent_to_move_white, key.0, &key.1, &child_keys)?;
        }
""" + entry)
    source = replace(source, "        p.child_keys = keys;", "        p.reply.clear();\n        p.child_keys = keys;")
    methods = """
    #[staticmethod]
    fn enable_private_replies() {
        CONTEXT_ON.store(true, Ordering::Relaxed);
        ROOT_TYPE_ENABLED.store(true, Ordering::Relaxed);
    }
    #[staticmethod]
    fn private_replies_enabled() -> bool { CONTEXT_ON.load(Ordering::Relaxed) }
    #[staticmethod]
    fn reply_counts() -> (usize,usize) {
        (CONTEXT_USED.load(Ordering::Relaxed), CONTEXT_MISSING.load(Ordering::Relaxed))
    }
    fn set_private_reply(&mut self, id: u32, visibility: u64, pieces: Vec<u64>) -> PyResult<()> {
        let n = self.nodes.get_mut(id as usize)
            .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("unknown response node"))?;
        n.reply = private_response(n.to_move_white, visibility, &pieces, &n.child_keys)?;
        Ok(())
    }
    fn private_reply_at(&self, id: u32) -> PyResult<Vec<f64>> {
        self.nodes.get(id as usize).map(|n| n.reply.clone())
            .ok_or_else(|| pyo3::exceptions::PyValueError::new_err("unknown response node"))
    }
"""
    return replace(source, "    #[staticmethod]\n    fn enable_root_opponent_type()", methods+"\n    #[staticmethod]\n    fn enable_root_opponent_type()")


def mirror(source):
    source = replace(source, "eq_mirror.sync_expansion(leaf, state)", "eq_mirror.sync_expansion(leaf, state, perspective)")
    source = replace(source, 'def sync_expansion(self, parent: "GTCFRTreeNode", state: GTCFRState)', 'def sync_expansion(self, parent: "GTCFRTreeNode", state: GTCFRState, perspective)')
    old = "            self.eng.link_children(pid, keys, child_ids)"
    return replace(source, old, old + """
            if parent.to_move != perspective and self.eng.private_replies_enabled():
                history = parent.obs_history_white if parent.rules.is_first_player(parent.to_move) else parent.obs_history_black
                self.eng.set_private_reply(pid, history[-1][0], list(history[-1][1]))
""")


def actor(source):
    source = replace(source, "EqEngine.enable_root_opponent_type()", "EqEngine.enable_private_replies()")
    old = "            before = self._opponent_engine_class.root_opponent_type_passes()"
    source = replace(source, old, old + "\n            used, missing = self._opponent_engine_class.reply_counts()")
    old = "            return move, row"
    return replace(source, old, """            end_used, end_missing = self._opponent_engine_class.reply_counts()
            row["contextReplies"] = {"used": end_used-used, "missing": end_missing-missing}
""" + old)

