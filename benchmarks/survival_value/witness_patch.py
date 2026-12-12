"""Add optional provenance to the exact release cursor. Original queue keys, deadlines and choices stay intact."""
from pathlib import Path
from benchmarks.opponent_slip.native import replace


def changed(source):
    def edit(old, new):
        nonlocal source
        source = replace(source, old, new)

    edit('#[derive(Clone, Copy)]\nstruct Pending { next_move: usize, ticket: u64 }',
         Path(__file__).with_name('witness.rs').read_text() + '\nstruct Pending { next_move: usize, ticket: u64, path: History }')
    edit('Pending{next_move,ticket}', 'Pending{next_move,ticket,path:None}')
    edit('    fn take(&mut self) -> Option<(Key,usize)> {', '''    fn take(&mut self) -> Option<(Key,usize)> {
        self.take_history().map(|(k,n,_)|(k,n))
    }
    fn take_history(&mut self) -> Option<(Key,usize,History)> {''')
    edit('Some((key,p.next_move))', 'Some((key,p.next_move,p.path))')
    edit('    white: bool, capacity:', '    witnesses: Option<WitnessStore>,\n    white: bool, capacity:')
    edit('let mut s=Self{white,capacity,', 'let mut s=Self{witnesses:None,white,capacity,')
    edit('fn add_input(&mut self, p: PackedPos, endpoint: usize, next_move: usize) {\n        self.input.insert((self.rank(&p),endpoint,p),next_move);', '''fn add_input(&mut self, p: PackedPos, endpoint: usize, next_move: usize, path: History) {
        let key=(self.rank(&p),endpoint,p);
        self.input.insert(key,next_move);
        if path.is_some() {
            if let Some(item)=self.input.items.get_mut(&key) {
                if item.path.is_none() { item.path=path; }
            }
        }''')
    edit('fn add_output(&mut self, p: PackedPos) {\n        if !self.output.insert(p) { return; }','''fn add_output(&mut self, p: PackedPos, path: History) {
        if let (Some(store),Some(witness))=(&mut self.witnesses,path) {
            store.outputs.entry(p).or_insert(witness);
        }
        if !self.output.insert(p) { return; }''')
    edit('self.output.remove(&drop); self.truncated=true;',
         'self.output.remove(&drop); if let Some(s)=&mut self.witnesses { s.outputs.remove(&drop); } self.truncated=true;')
    edit('self.add_input(p,endpoint,0); return 1;', '''let path=self.witnesses.as_mut().and_then(|s| s.outputs.remove(&p));
                self.add_input(p,endpoint,0,path); return 1;''')
    edit('let Some(((_,endpoint,pos),mut next_move))=self.input.take()', 'let Some(((_,endpoint,pos),mut next_move,path))=self.input.take_history()')
    edit('self.add_output(pos);', 'self.add_output(pos,path);')
    edit('if compatible {\n                if endpoint+1', '''if compatible {
                let child_path=match (&mut self.witnesses,&path) {
                    (Some(s),Some(parent)) => s.link(Some(parent.clone()),f as u16 | ((t as u16)<<6) | ((p as u16)<<12)),
                    _ => None
                };
                if endpoint+1''')
    edit('self.add_output(pack(&next));','self.add_output(pack(&next),child_path);')
    edit('self.add_input(pack(&next),endpoint+1,0);','self.add_input(pack(&next),endpoint+1,0,child_path);')
    edit('self.add_input(pos,endpoint,next_move);','self.add_input(pos,endpoint,next_move,path);')
    edit('s.add_output(pack(&parse_fen_lenient(&f)?));','s.add_output(pack(&parse_fen_lenient(&f)?),None);')
    edit('    fn get_by_index(&self, indices:', '''    fn enable_witnesses(&mut self, limit: usize) -> PyResult<()> {
        if self.witnesses.is_some() || !self.events.is_empty() || self.output.len()!=1 || limit==0 || limit>8000000 {
            return Err(pyo3::exceptions::PyValueError::new_err("enable once on a single declared initial board"));
        }
        let mut store=WitnessStore::new(limit);
        let root=store.link(None,0).unwrap();
        store.outputs.insert(*self.output.first().unwrap(),root);
        self.witnesses=Some(store); Ok(())
    }
    fn witness_stats(&self)->Option<(usize,usize,usize,usize)> {
        self.witnesses.as_ref().map(|s|(s.allocated.load(Ordering::Relaxed),s.peak,s.refused,s.outputs.len()))
    }
    fn witnesses_by_index(&self, endpoint: usize, generation:u64, indices:Vec<usize>)->PyResult<Vec<Option<Vec<u16>>>> {
        if endpoint!=self.endpoint() || generation!=self.generation || indices.len()>4096 || indices.iter().any(|i|*i>=self.size()) {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid witness snapshot or index"));
        }
        let store=self.witnesses.as_ref().ok_or_else(||pyo3::exceptions::PyValueError::new_err("witnesses disabled"))?;
        let mut order:Vec<_>=indices.iter().enumerate().map(|(i,j)|(*j,i)).collect();
        order.sort();
        let mut result=vec![None;indices.len()];
        let mut cursor=0;
        for (i,pos) in self.output.iter().enumerate() {
            if cursor==order.len() {break;}
            if order[cursor].0!=i {continue;}
            let path=store.outputs.get(pos).map(|tail| {
                let mut moves=Vec::with_capacity(endpoint);
                let mut link=tail;
                while let Some(parent)=&link.parent {moves.push(link.action); link=parent;}
                moves.reverse(); moves
            });
            if path.as_ref().is_some_and(|p|p.len()!=endpoint) {
                return Err(pyo3::exceptions::PyValueError::new_err("incomplete witness chain"));
            }
            while cursor<order.len() && order[cursor].0==i {
                result[order[cursor].1]=path.clone();cursor+=1;
            }
        }
        Ok(result)
    }
    fn get_by_index(&self, indices:''')
    return source
