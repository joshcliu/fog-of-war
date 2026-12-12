"""Generate the opt-in cursor from the pinned release source, using exact substitutions."""
from benchmarks.opponent_slip.native import replace


def source(text):
    text = replace(text, "use std::cmp::Reverse;", "use std::cmp::Reverse;\nuse std::collections::VecDeque;")
    text = replace(text, "    transfer: Option<usize>, output_endpoint: usize,", """
    old: VecDeque<(usize, BTreeSet<PackedPos>, BTreeSet<(u64,PackedPos)>)>,
    old_count: usize, ticks: u64, early_steps: u64, loans: u64,
    anchors: VecDeque<(usize, Vec<PackedPos>)>, tried: usize, output_endpoint: usize,""")
    marker = "    fn add_output(&mut self, p: PackedPos) {"
    text = replace(text, marker, """
    fn move_old(&mut self, oldest: bool) -> bool {
        let bank = if oldest { self.old.front_mut() } else { self.old.back_mut() };
        let Some((endpoint, boards, ranks)) = bank else { return false };
        let endpoint = *endpoint;
        let (_, pos) = ranks.pop_first().expect("empty old cohort");
        assert!(boards.remove(&pos));
        let exhausted = boards.is_empty();
        if exhausted {
            if oldest { self.old.pop_front(); } else { self.old.pop_back(); }
        }
        self.old_count -= 1;
        self.add_input(pos,endpoint,0);
        true
    }
    fn can_rewind(&self) -> bool {
        self.truncated && self.output.is_empty() && self.tried != self.events.len()
            && !self.anchors.is_empty()
    }
""" + marker)
    text = replace(text,"        if !self.output.insert(p) { return; }","""        if !self.output.insert(p) { return; }
        // Old and current publications share the original output cap. Moving
        // the old board into normal work retains its unexamined suffix.
        if self.old_count + self.output.len() > self.capacity && self.old_count > 0 {
            self.move_old(true);
        }""")
    start = text.index("        // Moving a published endpoint")
    end = text.index("        let Some(((_,endpoint,pos)", start)
    text = text[:start] + """        self.ticks += 1;
        // Feed four diverse ancestors immediately. While there are few
        // witnesses, spend seven of eight quanta catching admitted work up.
        // After eight current boards, spend half of the quanta widening.
        let scarce = self.output.len() < 8;
        let feed = self.ticks <= 4 || self.input.items.is_empty()
            || self.ticks % (if scarce { 8 } else { 2 }) == 0;
        if feed && self.move_old(self.ticks % 16 == 0) { return 1; }
        if self.old_count > 0 && scarce { self.early_steps += 1; }
        if self.input.items.is_empty() && self.can_rewind() {
            self.tried = self.events.len();
            let saved = self.anchors.iter().flat_map(|(e,bs)|bs.iter().map(move |p|(*e,*p))).collect::<Vec<_>>();
            for (e,p) in saved { self.add_input(p,e,0); }
            self.loans += 1;
        }
""" + text[end:]
    text = replace(text,"output:BTreeSet::new(),ranks:BTreeSet::new(),transfer:None,",
                   "output:BTreeSet::new(),ranks:BTreeSet::new(),old:VecDeque::new(),old_count:0,ticks:0,early_steps:0,loans:0,anchors:VecDeque::new(),tried:usize::MAX,")
    text = replace(text,"        if self.transfer.is_none() && !self.output.is_empty() {self.transfer=Some(self.output_endpoint);}", """        if !self.output.is_empty() {
            if self.capacity >= 128 && self.output_endpoint % 4 == 0 {
                if self.anchors.len() == 4 { self.anchors.pop_front(); }
                self.anchors.push_back((self.output_endpoint,self.ranks.iter().take(4).map(|(_,p)|*p).collect()));
            }
            self.old_count += self.output.len();
            self.old.push_back((self.output_endpoint,std::mem::take(&mut self.output),std::mem::take(&mut self.ranks)));
        }
        self.ticks=0;""")
    text = replace(text,"        if self.transfer.is_none() {self.output_endpoint=self.events.len();}","        self.output_endpoint=self.events.len();")
    # Reserve the sixteen archive slots out of the pending allowance.
    text = replace(text,"input:Work::new(capacity)","input:Work::new(if capacity>=128 {capacity-16} else {capacity})")
    text = replace(text,"self.input.capacity=self.capacity-1;","let normal_cap=if self.capacity>=128 {self.capacity-16} else {self.capacity};\n        self.input.capacity=normal_cap-1;")
    text = replace(text,"self.input.capacity=self.capacity;","self.input.capacity=normal_cap;")
    text = replace(text,"self.transfer.is_none() && self.input.items.is_empty()","self.old_count==0 && self.input.items.is_empty() && !self.can_rewind()")
    text = replace(text,"if self.transfer.is_some(){0}else{self.output.len()}","self.output.len()")
    return replace(text,"    fn scheduling_stats(&self)", """    fn frontier_stats(&self) -> (u64,u64,usize,usize) {
        (self.early_steps,self.loans,self.old_count,self.anchors.len())
    }
    fn scheduling_stats(&self)""")
