"""Instrument a copied bounded belief queue without changing its scheduling.

This patch is a diagnostic, not a retention policy. Counters are opt-in and
never participate in a key, cursor, rank, RNG draw, or admission decision.
"""


def replace_once(text, old, new):
    assert text.count(old) == 1, old[:100]
    return text.replace(old, new)


def patch(text):
    text = replace_once(text, 'struct Work {', '''// Endpoint rows: proposals, merges, evictions, services,
// transfer proposals/admitted/rejected/merged, tagged evictions/services/new.
// A tag lasts until the item's first service or eviction, not its descendants.
#[derive(Default)]
struct RetentionTelemetry {
    rows: Vec<[u64;11]>,
    transferred: BTreeSet<Key>,
}
impl RetentionTelemetry {
    fn bump(&mut self, endpoint: usize, field: usize) {
        if self.rows.len()<=endpoint {self.rows.resize(endpoint+1,[0;11]);}
        self.rows[endpoint][field]+=1;
    }
}

struct Work {''')
    text = replace_once(text,
        'capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,',
        'capacity: usize, ticket: u64, services: u64, old_services: u64, drops: u64,\n    telemetry: Option<RetentionTelemetry>,')
    text = replace_once(text,
        'capacity,ticket:0,services:0,old_services:0,drops:0}',
        'capacity,ticket:0,services:0,old_services:0,drops:0,telemetry:None}')
    text = replace_once(text,
        'let p=self.items.remove(&key).unwrap();',
        'let p=self.items.remove(&key).unwrap();\n        if let Some(t)=&mut self.telemetry {t.transferred.remove(&key);}')
    text = replace_once(text,
        'fn insert(&mut self, key: Key, next_move: usize) {',
        '''fn insert(&mut self, key: Key, next_move: usize) {
        if let Some(t)=&mut self.telemetry {t.bump(key.1,0);}''')
    text = replace_once(text,
        'if let Some(p)=self.items.get_mut(&key) {',
        '''if let Some(p)=self.items.get_mut(&key) {
            if let Some(t)=&mut self.telemetry {t.bump(key.1,1);}''')
    text = replace_once(text,
        'let key=*self.items.last_key_value().unwrap().0;\n            self.remove(key);self.drops+=1;',
        '''let key=*self.items.last_key_value().unwrap().0;
            if let Some(t)=&mut self.telemetry {
                t.bump(key.1,2);
                if t.transferred.contains(&key) {t.bump(key.1,8);}
            }
            self.remove(key);self.drops+=1;''')
    text = replace_once(text,
        'self.services+=1;if old{self.old_services+=1;}',
        '''self.services+=1;if old{self.old_services+=1;}
        if let Some(t)=&mut self.telemetry {
            t.bump(key.1,3);
            if t.transferred.contains(&key) {t.bump(key.1,9);}
        }''')
    text = replace_once(text, '    fn audit(&self) -> bool {', '''    fn note_transfer(&mut self, key: Key, existed: bool) {
        let admitted=self.items.contains_key(&key);
        if let Some(t)=&mut self.telemetry {
            t.bump(key.1,4);
            if admitted {
                t.bump(key.1,5);
                if existed {t.bump(key.1,7);}
                if t.transferred.insert(key) {t.bump(key.1,10);}
            } else {t.bump(key.1,6);}
        }
    }
    fn telemetry_rows(&self, endpoints: usize) -> Vec<Vec<u64>> {
        let Some(t)=&self.telemetry else {return Vec::new();};
        let n=endpoints.max(t.rows.len());
        let mut rows:Vec<Vec<u64>>=(0..n).map(|i| {
            let mut row=vec![i as u64,0,0];
            row.extend_from_slice(t.rows.get(i).unwrap_or(&[0;11]));row
        }).collect();
        for key in self.items.keys() {rows[key.1][1]+=1;}
        for key in &t.transferred {assert!(self.items.contains_key(key));rows[key.1][2]+=1;}
        rows
    }
    fn audit(&self) -> bool {''')
    text = replace_once(text,
        'self.ranks.remove(&(self.rank(&p),p)); self.add_input(p,endpoint,0); return 1;',
        '''self.ranks.remove(&(self.rank(&p),p));
                let key=(self.rank(&p),endpoint,p);
                let existed=self.input.items.contains_key(&key);
                self.add_input(p,endpoint,0);
                self.input.note_transfer(key,existed);return 1;''')
    text = replace_once(text,
        '    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {',
        '''    fn enable_retention_diagnostics(&mut self)->PyResult<()> {
        if !self.events.is_empty() || !self.input.items.is_empty() || self.input.telemetry.is_some() {
            return Err(pyo3::exceptions::PyValueError::new_err("enable diagnostics once, before history"));
        }
        self.input.telemetry=Some(RetentionTelemetry::default());Ok(())
    }
    fn retention_diagnostics(&self)->Vec<Vec<u64>> {
        self.input.telemetry_rows(self.events.len()+1)
    }
    #[staticmethod]
    fn retention_diagnostics_self_test()->PyResult<(u64,u64,u64)> {
        let p=pack(&parse_fen_lenient("4k3/8/8/8/8/8/8/4K3 w - - 0 1")?);
        let mut off=Work::new(2);let mut on=Work::new(2);
        on.telemetry=Some(RetentionTelemetry::default());
        // Immediate transfer rejection; acceptance and later eviction;
        // duplicate transfer admission; service; cursor suffix merging.
        let operations=[(5,0,0,false),(6,1,0,false),(7,2,0,true),
            (4,3,0,true),(1,4,0,false),(0,5,0,false),(0,5,0,true)];
        for (rank,endpoint,cursor,transfer) in operations {
            let key=(rank,endpoint,p);
            for q in [&mut off,&mut on] {
                let existed=q.items.contains_key(&key);q.insert(key,cursor);
                if transfer {q.note_transfer(key,existed);}
                assert!(q.audit());
            }
            assert!(off.items.keys().collect::<Vec<_>>()==on.items.keys().collect::<Vec<_>>());
            assert!(off.recent==on.recent);assert!(off.oldest==on.oldest);
        }
        assert!(off.take()==on.take());
        for q in [&mut off,&mut on] {
            q.insert((2,1,p),7);q.insert((2,1,p),2);
        }
        while !off.items.is_empty() {assert!(off.take()==on.take());}
        assert!(on.audit());assert_eq!(off.drops,on.drops);
        let rows=on.telemetry_rows(6);
        assert_eq!(rows[2][9],1); // rejected transfer: column 3+6
        // Check the named totals below as well; all tags must balance.
        let rejected:u64=rows.iter().map(|r|r[9]).sum();
        let evicted:u64=rows.iter().map(|r|r[11]).sum();
        let served:u64=rows.iter().map(|r|r[12]).sum();
        assert_eq!((rejected,evicted,served),(1,1,1));
        for r in &rows {assert_eq!(r[7],r[8]+r[9]);assert_eq!(r[13],r[2]+r[11]+r[12]);}
        assert!(off.telemetry_rows(6).is_empty());Ok((rejected,evicted,served))
    }
    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {''')
    return text
