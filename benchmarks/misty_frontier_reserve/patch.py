"""Default-off pending retention reserve over a copied, frozen native source.

Service order, cursors, board identity, output retention and search are unchanged.
The extra index is allocated only when enabled, before the first observation.
"""


def once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


RESERVE = r'''
// A quota for work that has already reached the last published endpoint.
// Per-endpoint rank maxima avoid scanning all retained boards on observation.
struct FrontierReserve {
    frontier: usize,
    quota: usize,
    recent_count: usize,
    by_endpoint: BTreeMap<usize, BTreeSet<Key>>,
    old_maxima: BTreeSet<Key>,
    redirected: u64,
    overflows: u64,
    advances: u64,
}
impl FrontierReserve {
    fn new(capacity: usize) -> Self {
        Self {frontier:0, quota:capacity/2, recent_count:0,
            by_endpoint:BTreeMap::new(), old_maxima:BTreeSet::new(),
            redirected:0, overflows:0, advances:0}
    }
    fn insert(&mut self, key: Key) {
        let bucket=self.by_endpoint.entry(key.1).or_default();
        if key.1<self.frontier {
            if let Some(old)=bucket.last() {assert!(self.old_maxima.remove(old));}
        } else {self.recent_count+=1;}
        assert!(bucket.insert(key));
        if key.1<self.frontier {self.old_maxima.insert(*bucket.last().unwrap());}
    }
    fn remove(&mut self, key: Key) {
        let bucket=self.by_endpoint.get_mut(&key.1).unwrap();
        if key.1<self.frontier {
            assert!(self.old_maxima.remove(bucket.last().unwrap()));
        } else {self.recent_count-=1;}
        assert!(bucket.remove(&key));
        if key.1<self.frontier {
            if let Some(new)=bucket.last() {self.old_maxima.insert(*new);}
        }
        if bucket.is_empty() {self.by_endpoint.remove(&key.1);}
    }
    fn advance(&mut self, endpoint: usize) {
        assert!(endpoint>=self.frontier);
        if endpoint==self.frontier {return;}
        // At most one bucket per observation endpoint, not one iteration per board.
        for (_, bucket) in self.by_endpoint.range(self.frontier..endpoint) {
            self.recent_count-=bucket.len();
            assert!(self.old_maxima.insert(*bucket.last().unwrap()));
        }
        self.frontier=endpoint;self.advances+=1;
    }
    fn victim(&mut self, ordinary: Key, available_capacity: usize) -> Key {
        self.overflows+=1;
        if ordinary.1>=self.frontier
            && self.recent_count<=self.quota.min(available_capacity)
            && !self.old_maxima.is_empty() {
            self.redirected+=1;*self.old_maxima.last().unwrap()
        } else {ordinary}
    }
    fn audit(&self, items: &BTreeMap<Key, Pending>) -> bool {
        let indexed:BTreeSet<Key>=self.by_endpoint.values().flat_map(|b|b.iter().copied()).collect();
        let actual:BTreeSet<Key>=items.keys().copied().collect();
        let maxima:BTreeSet<Key>=self.by_endpoint.range(..self.frontier)
            .map(|(_,b)|*b.last().unwrap()).collect();
        indexed==actual && self.by_endpoint.iter().all(|(e,b)|
            !b.is_empty() && b.iter().all(|k|k.1==*e))
            && self.old_maxima==maxima
            && self.recent_count==items.keys().filter(|k|k.1>=self.frontier).count()
    }
}
'''


METHODS = r'''
    fn enable_frontier_reserve(&mut self)->PyResult<()> {
        if !self.events.is_empty() || !self.input.items.is_empty() || self.input.reserve.is_some() {
            return Err(pyo3::exceptions::PyValueError::new_err("enable reserve once, before history"));
        }
        self.input.reserve=Some(FrontierReserve::new(self.capacity));Ok(())
    }
    fn frontier_reserve_stats(&self)->Vec<u64> {
        let Some(r)=&self.input.reserve else {return Vec::new();};
        vec![r.frontier as u64,r.quota as u64,r.recent_count as u64,
            r.old_maxima.len() as u64,r.redirected,r.overflows,r.advances]
    }
    #[staticmethod]
    fn frontier_reserve_self_test()->PyResult<(usize,u64)> {
        let p=pack(&parse_fen_lenient("4k3/8/8/8/8/8/8/4K3 w - - 0 1")?);
        let mut q=Work::new(4);q.reserve=Some(FrontierReserve::new(4));
        q.reserve.as_mut().unwrap().advance(10);
        for rank in 0..4 {q.insert((rank,1,p),7);}
        q.insert((90,10,p),7);q.insert((91,11,p),7);q.insert((92,10,p),7);
        assert!(q.items.contains_key(&(90,10,p)) && q.items.contains_key(&(91,11,p)));
        assert!(!q.items.contains_key(&(92,10,p)) && q.items.len()==4);
        q.insert((90,10,p),2);assert_eq!(q.items[&(90,10,p)].next_move,2);
        q.reserve.as_mut().unwrap().advance(11);
        q.insert((1000,11,p),0);
        assert!(q.items.contains_key(&(1000,11,p)) && !q.items.contains_key(&(90,10,p)));
        assert!(q.audit());assert_eq!(q.reserve.as_ref().unwrap().redirected,3);
        let mut borrow=Work::new(4);borrow.reserve=Some(FrontierReserve::new(4));
        for rank in 0..5 {borrow.insert((rank,10,p),0);}
        assert_eq!(borrow.reserve.as_ref().unwrap().recent_count,4);
        assert!(borrow.audit());
        // No-overflow service order and cursor equality against ordinary Work.
        let mut off=Work::new(64);let mut on=Work::new(64);
        on.reserve=Some(FrontierReserve::new(64));
        for rank in 0..32 {for w in [&mut off,&mut on] {w.insert((rank,(rank%8) as usize,p),3);}}
        on.reserve.as_mut().unwrap().advance(4);
        while !off.items.is_empty() {assert!(off.take()==on.take());assert!(on.audit());}
        // Independent small-vector eviction oracle: deterministic queue operations,
        // changing frontiers, duplicate keys and interrupted parent cursors.
        let mut checks=0;
        for capacity in [4usize,64usize] {
            let mut w=Work::new(capacity);w.reserve=Some(FrontierReserve::new(capacity));
            let mut z=123456789u64;let mut frontier=0usize;
            for i in 0..2048 {
                if i%37==0 {frontier+=1;w.reserve.as_mut().unwrap().advance(frontier);}
                if i%5==0 {w.take();}
                z=z.wrapping_mul(6364136223846793005).wrapping_add(1);
                let key=(z%257,(z.rotate_left(17) as usize)%(frontier+4),p);
                let cursor=(z%31) as usize;
                let mut expected:Vec<_>=w.items.iter().map(|(k,v)|(*k,v.next_move)).collect();
                if let Some(x)=expected.iter_mut().find(|x|x.0==key) {x.1=x.1.min(cursor);}
                else {expected.push((key,cursor));}
                expected.sort_by_key(|x|x.0);
                if expected.len()>capacity {
                    let last=expected.len()-1;
                    let recent=expected.iter().filter(|x|x.0.1>=frontier).count();
                    let remove=if expected[last].0.1>=frontier && recent<=capacity/2 {
                        expected.iter().rposition(|x|x.0.1<frontier).unwrap_or(last)
                    } else {last};
                    expected.remove(remove);
                }
                w.insert(key,cursor);
                let actual:Vec<_>=w.items.iter().map(|(k,v)|(*k,v.next_move)).collect();
                assert!(actual==expected && w.audit());checks+=1;
            }
        }
        Ok((checks,3))
    }
'''


def patch(text):
    text = once(text, 'struct Work {', RESERVE+'\nstruct Work {')
    text = once(text, 'capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,',
                'capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,\n    reserve: Option<FrontierReserve>,')
    text = once(text, 'capacity,ticket:0,services:0,old_services:0,drops:0}',
                'capacity,ticket:0,services:0,old_services:0,drops:0,reserve:None}')
    text = once(text, 'let p=self.items.remove(&key).unwrap();',
                'let p=self.items.remove(&key).unwrap();\n        if let Some(r)=&mut self.reserve {r.remove(key);}')
    text = once(text, 'self.recent.insert((Reverse(key.1),ticket,key));self.oldest.insert((ticket,key));',
                'self.recent.insert((Reverse(key.1),ticket,key));self.oldest.insert((ticket,key));\n        if let Some(r)=&mut self.reserve {r.insert(key);}')
    text = once(text, 'let key=*self.items.last_key_value().unwrap().0;\n            self.remove(key);self.drops+=1;',
                'let ordinary=*self.items.last_key_value().unwrap().0;\n            let key=if let Some(r)=&mut self.reserve {r.victim(ordinary,self.capacity)} else {ordinary};\n            self.remove(key);self.drops+=1;')
    text = once(text, 'self.items.len()<=self.capacity && self.items.len()==self.recent.len()',
                'self.reserve.as_ref().map_or(true,|r|r.audit(&self.items))\n            && self.items.len()<=self.capacity && self.items.len()==self.recent.len()')
    text = once(text, 'if self.transfer.is_none() && !self.output.is_empty() {self.transfer=Some(self.output_endpoint);}',
                'if self.transfer.is_none() && !self.output.is_empty() {\n            self.transfer=Some(self.output_endpoint);\n            if let Some(r)=&mut self.input.reserve {r.advance(self.output_endpoint);}\n        }')
    text = once(text, '    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {',
                METHODS+'\n    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {')
    return text
