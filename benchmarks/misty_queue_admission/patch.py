"""Default-off rejection fast path for the frozen pending-work queue.

Apply only to a separate, hash-verified build. No retention policy changes:
new tickets and drop counters are consumed exactly as in insert-then-evict.
The active reserve study and frozen native module are never edited here.
"""
import hashlib

SOURCE_SHA256 = 'b2c040e7a8fdab0dd5afba4b3b71a04fc29edf06ab8a15f79802f37f38e36401'


def patch(text):
    assert hashlib.sha256(text.encode()).hexdigest() == SOURCE_SHA256

    def once(old, new):
        nonlocal text
        assert text.count(old) == 1, old[:100]
        text = text.replace(old, new)

    once('capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,',
         'capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,\n'
         '    fast_admission: bool, admission_skips: u64,')
    once('capacity,ticket:0,services:0,old_services:0,drops:0}',
         'capacity,ticket:0,services:0,old_services:0,drops:0,\n'
         '            fast_admission:false,admission_skips:0}')
    once('''        let ticket=self.ticket; self.ticket+=1;
        self.items.insert(key,Pending{next_move,ticket});''', '''        let ticket=self.ticket; self.ticket+=1;
        // Duplicate merging was handled above. If this new key would be
        // inserted and immediately evicted, preserve those exact side effects
        // without modifying any of the three indexes. This also handles the
        // temporary zero capacity while a capacity-one parent is in flight.
        if self.fast_admission && self.items.len()==self.capacity
            && (self.capacity==0 || self.items.last_key_value()
                .map_or(false, |(last,_)| key>*last)) {
            self.drops+=1; self.admission_skips+=1; return;
        }
        self.items.insert(key,Pending{next_move,ticket});''')
    once('    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {', '''    fn enable_fast_queue_admission(&mut self)->PyResult<()> {
        if !self.events.is_empty() || !self.input.items.is_empty()
            || self.input.services!=0 || self.input.fast_admission {
            return Err(pyo3::exceptions::PyValueError::new_err(
                "enable fast queue admission once, before history"));
        }
        self.input.fast_admission=true; Ok(())
    }
    fn queue_admission_stats(&self)->(bool,u64) {
        (self.input.fast_admission,self.input.admission_skips)
    }
    // Diagnostic-only state digest. It never drives admission, RNG or play.
    // Native oracle checks below compare complete structures, not this digest.
    fn queue_admission_fingerprint(&self)->u64 {
        use std::hash::{Hash,Hasher};
        let mut h=std::collections::hash_map::DefaultHasher::new();
        for (key,pending) in &self.input.items {
            key.hash(&mut h);pending.next_move.hash(&mut h);pending.ticket.hash(&mut h);
        }
        self.input.recent.hash(&mut h);self.input.oldest.hash(&mut h);
        self.input.capacity.hash(&mut h);self.input.ticket.hash(&mut h);
        self.input.services.hash(&mut h);self.input.old_services.hash(&mut h);
        self.input.drops.hash(&mut h);h.finish()
    }
    #[staticmethod]
    fn queue_admission_self_test()->PyResult<(usize,u64)> {
        fn same(a:&Work,b:&Work) {
            assert!(a.audit() && b.audit());
            assert_eq!(a.capacity,b.capacity);assert_eq!(a.ticket,b.ticket);
            assert_eq!(a.services,b.services);assert_eq!(a.old_services,b.old_services);
            assert_eq!(a.drops,b.drops);assert!(a.recent==b.recent && a.oldest==b.oldest);
            assert_eq!(a.items.len(),b.items.len());
            for ((ka,pa),(kb,pb)) in a.items.iter().zip(b.items.iter()) {
                assert!(ka==kb);assert_eq!(pa.next_move,pb.next_move);
                assert_eq!(pa.ticket,pb.ticket);
            }
        }
        let p=pack(&parse_fen_lenient("4k3/8/8/8/8/8/8/4K3 w - - 0 1")?);
        let mut checks=0;let mut skips=0;
        for capacity in [0usize,1,2,16,256] {
            let mut old=Work::new(capacity);let mut fast=Work::new(capacity);
            fast.fast_admission=true;
            for i in 0..4096usize {
                // Repeated ranks, distinct complete keys, cursor merges in
                // both directions, full and non-full queues, and both ends
                // of the retention ordering. These are queue fixtures only.
                let mut pos=p;pos.halfmoves=(i%5) as u32;
                let rank=if i%3==0 {i as u64} else {((i*37)%97) as u64};
                let key=(rank,(i%7),pos);
                let cursor=(i*13)%43;
                for q in [&mut old,&mut fast] {q.insert(key,cursor);}
                same(&old,&fast);checks+=1;
                if i%11==0 {
                    for q in [&mut old,&mut fast] {
                        q.insert(key,cursor+3);q.insert(key,cursor.saturating_sub(2));
                    }
                    same(&old,&fast);checks+=1;
                }
                if i%4==0 {
                    assert!(old.take()==fast.take());same(&old,&fast);checks+=1;
                }
                if capacity>0 && i%13==0 {
                    // Model the actual in-flight reservation: take one item
                    // before lowering the temporary capacity, then restore it.
                    let taken=old.take();assert!(taken==fast.take());
                    for q in [&mut old,&mut fast] {
                        q.capacity=capacity-1;q.insert((u64::MAX,i,p),0);
                        q.capacity=capacity;
                        if let Some((key,next))=taken {q.insert(key,next);}
                    }
                    same(&old,&fast);checks+=1;
                }
            }
            while !old.items.is_empty() {
                assert!(old.take()==fast.take());same(&old,&fast);checks+=1;
            }
            assert_eq!(old.admission_skips,0);assert!(fast.admission_skips>0);
            skips+=fast.admission_skips;
        }
        Ok((checks,skips))
    }
    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {''')
    once('    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {', '''    #[staticmethod]
    fn queue_admission_benchmark(capacity:usize,steps:usize,seed:u64,
        enabled:bool,profile:&str)->PyResult<(f64,u64,u64,u64,u64,usize,u64)> {
        use std::hash::{Hash,Hasher};
        if capacity==0 || capacity>262144 || steps==0 || steps>2097152
            || !["mixed","reject","unfilled"].contains(&profile) {
            return Err(pyo3::exceptions::PyValueError::new_err("invalid queue benchmark"));
        }
        fn draw(state:&mut u64)->u64 {
            *state=state.wrapping_add(0x9e3779b97f4a7c15);
            let mut z=*state;z=(z^(z>>30)).wrapping_mul(0xbf58476d1ce4e5b9);
            z=(z^(z>>27)).wrapping_mul(0x94d049bb133111eb);z^(z>>31)
        }
        let base=pack(&parse_fen_lenient("4k3/8/8/8/8/8/8/4K3 w - - 0 1")?);
        let mut q=Work::new(capacity);q.fast_admission=enabled;
        let mut state=seed;
        if profile!="unfilled" {
            for i in 0..capacity {
                let mut pos=base;pos.fullmoves=(i+1) as u32;
                let z=draw(&mut state);
                let rank=if profile=="reject" {i as u64} else {z};
                q.insert((rank,(z%64) as usize,pos),0);
            }
        }
        assert!(q.audit());assert_eq!(q.drops,0);
        // Initialization and final exact-index checks are outside the measured
        // operation loop. This is an isolated synthetic kernel, not a game.
        let start=Instant::now();
        for i in 0..steps {
            let z=draw(&mut state);
            let mut pos=base;pos.fullmoves=(capacity+i+1) as u32;
            let rank=if profile=="reject" {u64::MAX-i as u64} else {z};
            let key=if profile=="mixed" && i%8==0 && !q.items.is_empty() {
                *q.items.first_key_value().unwrap().0
            } else {(rank,(z%64) as usize,pos)};
            q.insert(key,(i%43) as usize);
            if profile=="unfilled" || (profile=="mixed" && i%4==0) {q.take();}
        }
        let elapsed=start.elapsed().as_secs_f64();
        assert!(q.audit());
        let mut h=std::collections::hash_map::DefaultHasher::new();
        for (key,pending) in &q.items {
            key.hash(&mut h);pending.next_move.hash(&mut h);pending.ticket.hash(&mut h);
        }
        q.recent.hash(&mut h);q.oldest.hash(&mut h);q.ticket.hash(&mut h);
        q.services.hash(&mut h);q.old_services.hash(&mut h);q.drops.hash(&mut h);
        Ok((elapsed,q.admission_skips,q.drops,h.finish(),q.services,q.items.len(),q.ticket))
    }
    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {''')
    return text
