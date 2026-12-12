    // These opt-in methods do not run during ordinary play. The wire records
    // all semantic fields and rebuilds only redundant ordering indexes.
    fn private_checkpoint<'py>(&self, py: Python<'py>) -> PyResult<Bound<'py,pyo3::types::PyBytes>> {
        if !self.input.audit() || self.input.capacity!=self.capacity {return Err(checkpoint_error());}
        let mut out=b"FOWBEL01".to_vec();
        out.push(self.white as u8); checkpoint_u64(&mut out,self.capacity as u64);
        checkpoint_u64(&mut out,self.seed); checkpoint_u64(&mut out,self.events.len() as u64);
        for e in &self.events {
            out.push(e.own as u8); out.extend_from_slice(&[e.mv.0,e.mv.1,e.mv.2]);
            checkpoint_u64(&mut out,e.vis);
            for x in e.masks {checkpoint_u64(&mut out,x);}
            out.push((e.cap+1) as u8);out.push((e.landing+1) as u8);
        }
        checkpoint_u64(&mut out,self.transfer.map_or(u64::MAX,|x|x as u64));
        checkpoint_u64(&mut out,self.output_endpoint as u64);out.push(self.truncated as u8);
        for x in [self.generation,self.transitions,self.completions,self.batches,
            self.max_batch as u64,self.deadline_yields,self.input.ticket,
            self.input.services,self.input.old_services,self.input.drops] {checkpoint_u64(&mut out,x);}
        checkpoint_u64(&mut out,self.output.len() as u64);
        for p in &self.output {checkpoint_pos(&mut out,p);}
        checkpoint_u64(&mut out,self.input.items.len() as u64);
        for ((rank,endpoint,p),pending) in &self.input.items {
            checkpoint_u64(&mut out,*rank);checkpoint_u64(&mut out,*endpoint as u64);
            checkpoint_pos(&mut out,p);checkpoint_u64(&mut out,pending.next_move as u64);
            checkpoint_u64(&mut out,pending.ticket);
        }
        let digest=checkpoint_hash(&out);checkpoint_u64(&mut out,digest);
        Ok(pyo3::types::PyBytes::new(py,&out))
    }
    #[staticmethod]
    fn from_private_checkpoint(bytes: &[u8]) -> PyResult<Self> {
        // A caller also stores SHA256 and source hashes. This checksum catches
        // accidental corruption; it is not an authentication boundary.
        if bytes.len()<16 || bytes.len()>96*1024*1024 || &bytes[..8]!=b"FOWBEL01" {
            return Err(checkpoint_error());
        }
        let (data,digest)=bytes.split_at(bytes.len()-8);
        if checkpoint_hash(data)!=u64::from_le_bytes(digest.try_into().unwrap()) {return Err(checkpoint_error());}
        let mut r=CheckpointReader{data,at:8};let white=r.boolean()?;
        let capacity=r.count(262144)?;if capacity==0 {return Err(checkpoint_error());}
        let seed=r.u64()?;let count=r.count(1000)?;let mut events=Vec::with_capacity(count);
        for _ in 0..count {
            let own=r.boolean()?;let mv=(r.byte()?,r.byte()?,r.byte()?);let vis=r.u64()?;
            let mut masks=[0;12];for x in &mut masks {*x=r.u64()?;}
            let cap=r.byte()? as i32-1;let landing=r.byte()? as i32-1;
            if mv.0>=64 || mv.1>=64 || mv.2>6 || cap>63 || landing>63 {return Err(checkpoint_error());}
            events.push(Event{own,mv,vis,masks,cap,landing});
        }
        let transfer=r.u64()?;
        let transfer=if transfer==u64::MAX {None} else if transfer<count as u64 {Some(transfer as usize)} else {return Err(checkpoint_error());};
        let output_endpoint=r.count(count)?;let truncated=r.boolean()?;
        let generation=r.u64()?;let transitions=r.u64()?;let completions=r.u64()?;
        let batches=r.u64()?;let max_batch=r.count(32)?;let deadline_yields=r.u64()?;
        let ticket=r.u64()?;let services=r.u64()?;let old_services=r.u64()?;let drops=r.u64()?;
        if old_services>services || (drops>0 && !truncated) {return Err(checkpoint_error());}
        if transfer.is_none() && output_endpoint!=count {return Err(checkpoint_error());}
        if transfer.is_some() && transfer!=Some(output_endpoint) {return Err(checkpoint_error());}
        let mut s=Self{white,capacity,seed,events,input:Work::new(capacity),output:BTreeSet::new(),
            ranks:BTreeSet::new(),transfer,output_endpoint,truncated,generation,transitions,completions,
            batches,max_batch,deadline_yields};
        s.input.ticket=ticket;s.input.services=services;s.input.old_services=old_services;s.input.drops=drops;
        let output_count=r.count(capacity)?;
        for _ in 0..output_count {
            let p=r.pos()?;
            if !s.output.insert(p) || !s.ranks.insert((s.rank(&p),p)) {return Err(checkpoint_error());}
        }
        let input_count=r.count(capacity)?;
        for _ in 0..input_count {
            let rank=r.u64()?;let endpoint=r.count(count)?;let p=r.pos()?;
            let next_move=r.count(4096)?;let pending_ticket=r.u64()?;
            if rank!=s.rank(&p) || pending_ticket>=ticket {return Err(checkpoint_error());}
            let key=(rank,endpoint,p);
            if s.input.items.insert(key,Pending{next_move,ticket:pending_ticket}).is_some()
                || !s.input.recent.insert((Reverse(endpoint),pending_ticket,key))
                || !s.input.oldest.insert((pending_ticket,key)) {return Err(checkpoint_error());}
        }
        if r.at!=data.len() || !s.input.audit() {return Err(checkpoint_error());}
        Ok(s)
    }

