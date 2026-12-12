"""Isolated opponent-capture expansion prior; no change to CFR utilities."""


def once(text, old, new):
    assert text.count(old) == 1, old[:120]
    return text.replace(old, new)


METHODS = r'''
    /// Configure only on an empty tree; the normal search reset clears counters.
    fn enable_capture_probe(&mut self, perspective_white: bool) -> PyResult<()> {
        if !self.nodes.is_empty() {
            return Err(pyo3::exceptions::PyValueError::new_err("capture probe needs empty tree"));
        }
        self.capture_probe_side = Some(perspective_white);
        Ok(())
    }
    fn capture_probe_summary(&self) -> (bool,u64,u64) {
        (self.capture_probe_side.is_some(),self.capture_probe_eligible,self.capture_probe_forced)
    }
    /// Diagnostic readout of the same private-hypothesis classifier used below.
    fn capture_probe_children(&self, node_id: u32) -> Vec<u32> {
        let Some(node)=self.nodes.get(node_id as usize) else {return Vec::new();};
        let Some(NodePos::Chess(p))=&node.pos else {return Vec::new();};
        let before=unpack(p);
        let victim=if node.to_move_white {Color::Black} else {Color::White};
        let count=before.board.by_color(victim).0.count_ones();
        node.child_nodes.iter().copied().filter(|&child| {
            if self.kluss_keep.as_ref().map_or(false,|keep| !keep.contains(&child)) {return false;}
            let c=&self.nodes[child as usize];
            if c.is_terminal {return false;}
            match &c.pos {
                Some(NodePos::Chess(cp))=>unpack(cp).board.by_color(victim).0.count_ones()<count,
                _=>false,
            }
        }).collect()
    }
'''


def patch(text):
    text=once(text,'    seed_once: bool,','    seed_once: bool,\n    capture_probe_side: Option<bool>,\n    capture_probe_eligible: u64,\n    capture_probe_forced: u64,')
    text=once(text,'            seed_once: false,','            seed_once: false,\n            capture_probe_side: None,\n            capture_probe_eligible: 0,\n            capture_probe_forced: 0,')
    text=once(text,'    fn select_leaf(&mut self, root_id: u32, exploring_white: bool) -> Option<u32> {',METHODS+'\n    fn select_leaf(&mut self, root_id: u32, exploring_white: bool) -> Option<u32> {')
    a=text.index('    fn select_leaf(');b=text.index('    /// Compute the k-KLUSS',a)
    segment=text[a:b]
    segment=once(segment,'            } else {\n                eq_sample(&strategy, &mut self.sel_rng)\n            };',r'''            } else {
                // Search allocation only: no regret, value, belief or action mask
                // changes. A capture is identified inside a hypothetical board,
                // never from the real referee position. Quiet branches retain 75%
                // of the original sampling route. Respect the existing KLUSS set.
                let captures=if self.capture_probe_side==Some(exploring_white)
                    && to_move_white!=exploring_white {
                    self.capture_probe_children(node_id)
                } else {Vec::new()};
                if !captures.is_empty() {
                    self.capture_probe_eligible+=1;
                    if self.sel_rng.next_f64()<0.25 {
                        self.capture_probe_forced+=1;
                        let c=captures[mt_randbelow(&mut self.sel_rng,captures.len())];
                        kept_indices.iter().position(|&i|children[i]==c).unwrap()
                    } else {eq_sample(&strategy,&mut self.sel_rng)}
                } else {eq_sample(&strategy,&mut self.sel_rng)}
            };''')
    text=text[:a]+segment+text[b:]
    for name in ('reset_tree','reset_tree_keep_infosets','reset_for_carryover'):
        anchor=f'    fn {name}(&mut self, words: Vec<u32>, index: usize) {{'
        text=once(text,anchor,anchor+'\n        self.capture_probe_eligible=0;self.capture_probe_forced=0;')
    return text


def python_hook(text):
    anchor='    eng = _bounded.wrap_eq(eng)\n'
    return once(text,anchor,anchor+'''    if os.environ.get("FOW_CAPTURE_EXPANSION") == "1":
        if carryover_infosets or carryover_subtree:
            raise ValueError("capture expansion requires fresh search trees")
        eng.enable_capture_probe(persp_white)
''')
