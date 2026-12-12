"""Install a topology cache only in the full-width reach-weighted solver."""
from pathlib import Path
from benchmarks.opponent_slip.native import replace


def changed(source):
    source=replace(source,"pub struct EqEngine {","pub struct EqEngine {\n    reach_schedule: Option<ReachSchedule>,")
    source=replace(source,"        EqEngine {","        EqEngine {\n            reach_schedule: None,")
    marker="struct EqReachDelta {"
    source=replace(source,marker,Path(__file__).with_name("schedule.rs.inc").read_text()+"\n"+marker)
    a=source.index("        let mut deltas: Vec<Option<EqReachDelta>>",source.index("fn equilibrium_pass_reach_weighted("))
    b=source.index("        Ok(())",a)
    source=source[:a]+"""        if self.reach_schedule.as_ref().map(|s| s.roots.as_slice()) != Some(root_ids.as_slice()) {
            let plan = ReachSchedule::build(&self.nodes,&root_ids)
                .map_err(pyo3::exceptions::PyValueError::new_err)?;
            self.reach_schedule = Some(plan);
        }
        self.reach_schedule.as_mut().unwrap().pass(&self.nodes,&mut self.infosets,perspective_white,&weights);
"""+source[b:]
    # Appending an unlinked node cannot change an existing root's forest.
    # Invalidate before changing any adjacency, including same-size relinks.
    for method in ("reset_tree","reset_tree_keep_infosets","reset_for_carryover","expand_node","link_children"):
        start=source.index("    fn "+method+"(")
        opening=source.index(" {",start)+2
        source=source[:opening]+"\n        self.reach_schedule = None;"+source[opening:]
    return source
