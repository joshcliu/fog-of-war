"""Interleave published roots by existing seeded rank; disabled by default."""


def once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


def patch(text):
    text = once(text, 'transfer: Option<usize>, output_endpoint: usize,',
        'transfer: Option<usize>, output_endpoint: usize,\n    seeded_transfer: bool, reordered_transfers: u64,')
    text = once(text, 'output_endpoint:0,truncated:false,',
        'output_endpoint:0,seeded_transfer:false,reordered_transfers:0,truncated:false,')
    text = once(text, '    fn step(&mut self, end: Instant, remaining: usize) -> usize {', '''
    fn take_transfer_output(&mut self) -> Option<PackedPos> {
        let ordinary=*self.output.first()?;
        let chosen=if self.seeded_transfer {self.ranks.first().unwrap().1} else {ordinary};
        if chosen!=ordinary {self.reordered_transfers+=1;}
        assert!(self.output.remove(&chosen));
        assert!(self.ranks.remove(&(self.rank(&chosen),chosen)));
        Some(chosen)
    }
    fn step(&mut self, end: Instant, remaining: usize) -> usize {''')
    text = once(text, '''if let Some(p)=self.output.pop_first() {
                self.ranks.remove(&(self.rank(&p),p)); self.add_input(p,endpoint,0); return 1;''',
        '''if let Some(p)=self.take_transfer_output() {
                self.add_input(p,endpoint,0); return 1;''')
    text = once(text, '    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {', '''
    fn enable_seeded_transfer(&mut self)->PyResult<()> {
        if !self.events.is_empty() || !self.input.items.is_empty() || self.seeded_transfer {
            return Err(pyo3::exceptions::PyValueError::new_err("enable once before history"));
        }
        self.seeded_transfer=true;Ok(())
    }
    fn transfer_order_stats(&self)->(bool,u64) {(self.seeded_transfer,self.reordered_transfers)}
    #[staticmethod]
    fn transfer_order_self_test()->PyResult<usize> {
        let fens:Vec<String>=(1..=64).map(|i|format!("4k3/8/8/8/8/8/8/4K3 w - - 0 {}",i)).collect();
        let mut original=Self::new(fens.clone(),true,128,919191)?;
        let mut seeded=Self::new(fens,true,128,919191)?;
        seeded.enable_seeded_transfer()?;
        let legacy:Vec<_>=original.output.iter().copied().collect();
        let ranked:Vec<_>=seeded.ranks.iter().map(|(_,p)|*p).collect();
        assert_eq!(legacy.len(),64);assert!(legacy!=ranked);
        for i in 0..64 {
            assert!(original.take_transfer_output()==Some(legacy[i]));
            assert!(seeded.take_transfer_output()==Some(ranked[i]));
            assert_eq!(original.output.len(),original.ranks.len());
            assert_eq!(seeded.output.len(),seeded.ranks.len());
        }
        assert!(original.take_transfer_output().is_none() && seeded.take_transfer_output().is_none());
        assert_eq!(original.reordered_transfers,0);assert!(seeded.reordered_transfers>0);
        assert!(legacy.iter().collect::<BTreeSet<_>>()==ranked.iter().collect::<BTreeSet<_>>());
        Ok(64)
    }
    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {''')
    return text
