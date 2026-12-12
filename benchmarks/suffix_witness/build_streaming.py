"""Isolated extension of the qualified witness API; preserve old APIs."""
from pathlib import Path
from benchmarks.suffix_witness import build
from benchmarks.misty_cfr_workspace.build import once,unpack
ROOT=Path(__file__).resolve().parents[2]

def prepare(plan):
    report=build.prepare(plan);target=ROOT/plan['build']/'source/fow_rust/src'
    text=(ROOT/'benchmarks/suffix_witness/witness.rs').read_text()
    text=text.replace('SuffixWitness','StreamingWitness')
    text=once(text,'struct Lane { root: usize, stack:', 'struct Lane { root: usize, base_depth: usize, stack:')
    text=text.replace('Lane{root:0,stack:', 'Lane{root:0,base_depth:0,stack:')
    text=text.replace('root:0,stack:Vec::new(),path:Vec::new()', 'root:0,base_depth:0,stack:Vec::new(),path:Vec::new()')
    text=once(text,'lane.root=self.next_root;self.next_root+=1;lane.path.clear();',
        'lane.root=self.next_root;self.next_root+=1;lane.path.clear();lane.base_depth=0;')
    text=once(text,'let depth=lane.stack.len()-1;', 'let depth=lane.base_depth+lane.stack.len()-1;')
    begin=text.index('        if fens.is_empty()');end=text.index('\n    fn append(',begin)
    old=text[begin:end]
    # Keep all validation/sorting in a native constructor that can also accept
    # exact PackedPos snapshots directly, avoiding FEN export/parse overhead.
    body=old[:old.rfind('\n    }')]
    body=body.replace('fens.is_empty()||fens.len()>262144','roots.is_empty()||roots.len()>262144')
    parsed='''        let mut roots=fens.iter().map(|f|parse_fen_lenient(f).map(|p|pack(&p)))
            .collect::<PyResult<Vec<_>>>()?;
'''
    body=once(body,parsed,'')
    text=once(text,old,'''        let roots=fens.iter().map(|f|parse_fen_lenient(f).map(|p|pack(&p)))
            .collect::<PyResult<Vec<_>>>()?;
        Self::from_packed(roots,white,seed,lanes,limit)
    }''')
    helper='''    pub(super) fn from_packed(mut roots:Vec<PackedPos>,white:bool,seed:u64,lanes:usize,limit:usize)->PyResult<Self> {
'''+body+'\n    }\n'
    assert text.count('impl StreamingWitness {\n')==2
    text=text.replace('impl StreamingWitness {\n', 'impl StreamingWitness {\n'+helper,1)
    text=once(text,'if self.started||masks.len()!=12', 'if masks.len()!=12')
    old='''        self.events.push(Event{own,mv,vis,masks:masks.try_into().unwrap(),cap,landing});Ok(())'''
    new='''        let reusable=self.lanes.iter().filter(|l|l.stack.is_empty()).count();
        if self.lanes.len()+self.outputs.len().saturating_sub(reusable)>512 {
            return Err(pyo3::exceptions::PyValueError::new_err("witness continuation capacity"));
        }
        let depth=self.events.len();
        self.events.push(Event{own,mv,vis,masks:masks.try_into().unwrap(),cap,landing});
        // All previously published endpoints now become explicit resumable
        // continuations. No old endpoint remains published under a new ledger.
        let prior=std::mem::take(&mut self.outputs);
        for (pos,(root,path)) in prior {
            let lane=Lane{root,base_depth:depth,stack:vec![self.frame(pos,depth)],path};
            if let Some(index)=self.lanes.iter().position(|l|l.stack.is_empty()) {
                self.lanes[index]=lane;
            }else{self.lanes.push(lane);}
        }
        Ok(())'''
    text=once(text,old,new)
    text=once(text,'    fn size(&self)->usize {self.outputs.len()}',
        '    fn size(&self)->usize {self.outputs.len()}\n    fn endpoint(&self)->usize {self.events.len()}')
    text=text.replace('// Even zero-time calls lock the ledger; no hidden state reset on resume.',
        '// A new observation may extend the ledger, but never resets cursors.')
    (target/'streaming_witness.rs').write_text(text)
    path=target/'lib.rs';lib=path.read_text()
    lib=once(lib,'mod suffix_witness;','mod suffix_witness;\nmod streaming_witness;')
    lib=once(lib,'    m.add_class::<suffix_witness::SuffixWitness>()?;',
        '    m.add_class::<suffix_witness::SuffixWitness>()?;\n    m.add_class::<streaming_witness::StreamingWitness>()?;')
    path.write_text(lib)
    path=target/'bounded.rs';bounded=path.read_text()
    method='''    fn fork_exact_witness(&self,seed:u64)->PyResult<super::streaming_witness::StreamingWitness> {
        if !self.finished()||self.truncated||self.output.is_empty() {
            return Err(pyo3::exceptions::PyValueError::new_err("checkpoint requires complete untruncated support"));
        }
        super::streaming_witness::StreamingWitness::from_packed(
            self.output.iter().copied().collect(),self.white,seed,64,32)
    }
    fn audit_contains_placements(&self,fens:Vec<String>)->PyResult<Vec<bool>> {
        if fens.len()>64 {return Err(pyo3::exceptions::PyValueError::new_err("audit query too large"));}
        let wanted=fens.iter().map(|f|parse_fen_lenient(f).map(|p|pack(&p).board))
            .collect::<PyResult<Vec<_>>>()?;
        let mut found=vec![false;wanted.len()];
        if self.transfer.is_none() {
            for pos in &self.output {
                for (i,board) in wanted.iter().enumerate() {
                    if pos.board==*board {found[i]=true;}
                }
            }
        }
        Ok(found)
    }
'''
    bounded=once(bounded,'    fn scheduling_stats(&self)',method+'    fn scheduling_stats(&self)')
    path.write_text(bounded)
    report.update(changed=['src/lib.rs','src/bounded.rs','src/suffix_witness.rs','src/streaming_witness.rs'],
        mainQueueAlgorithmChanged=False,onlineCheckpoint=True)
    return report
