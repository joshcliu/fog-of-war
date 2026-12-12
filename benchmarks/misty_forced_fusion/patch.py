"""Default-off fusion of an already delivered own event during old-branch replay.

No observation is anticipated. The forced move and observation must already be
in the event ledger. The extra move check consumes a work unit and real time.
"""


def once(text, old, new):
    assert text.count(old) == 1, old[:120]
    return text.replace(old, new)


METHODS = r'''
    fn enable_forced_fusion(&mut self)->PyResult<()> {
        if !self.events.is_empty() || !self.input.items.is_empty() || self.fuse_own {
            return Err(pyo3::exceptions::PyValueError::new_err("enable fusion once before history"));
        }
        self.fuse_own=true;Ok(())
    }
    fn forced_fusion_stats(&self)->(bool,u64,u64,u64,u64) {
        (self.fuse_own,self.fusion_probes,self.fusion_accepted,
         self.fusion_rejected,self.fusion_deferred)
    }
'''


FUSED = r'''
            if compatible {
                let mut child_endpoint=endpoint+1;
                // Only the immediately following, ALREADY DELIVERED own event
                // is deterministic. Never skip another opponent branch.
                if self.fuse_own && !ev.own && child_endpoint<self.events.len()
                    && self.events[child_endpoint].own {
                    if done<remaining.min(32) && Instant::now()<end {
                        let forced=self.events[child_endpoint].clone();
                        self.fusion_probes+=1;done+=1;
                        // Count this extra application/check explicitly. Even an
                        // illegal forced move uses a work unit; no free lookahead.
                        self.transitions+=1;
                        let legal=next.turn==perspective &&
                            gen_fow_pseudo_legal_moves(&next,perspective).contains(&forced.mv);
                        if !legal {self.fusion_rejected+=1;continue;}
                        let (ff,tt,pp)=forced.mv;
                        let after=apply_move_to_setup(&next,
                            unsafe {Square::new_unchecked(ff as u32)},
                            unsafe {Square::new_unchecked(tt as u32)},role_from_int(pp));
                        let fw=[forced.masks[0],forced.masks[1],forced.masks[2],
                                forced.masks[3],forced.masks[4],forced.masks[5]];
                        let fb=[forced.masks[6],forced.masks[7],forced.masks[8],
                                forced.masks[9],forced.masks[10],forced.masks[11]];
                        if !visible_consistent(&after,perspective,forced.vis,&fw,&fb) {
                            self.fusion_rejected+=1;continue;
                        }
                        self.fusion_accepted+=1;next=after;child_endpoint+=1;
                    } else {
                        // A deadline or work boundary preserves the ordinary
                        // intermediate continuation with its original endpoint.
                        self.fusion_deferred+=1;
                    }
                }
                if child_endpoint==self.events.len(){self.add_output(pack(&next));self.completions+=1;}
                else{self.add_input(pack(&next),child_endpoint,0);}
            }
'''


def patch(text):
    text = once(text,
        'batches: u64, max_batch: usize, deadline_yields: u64,',
        'batches: u64, max_batch: usize, deadline_yields: u64,\n    fuse_own: bool, fusion_probes:u64, fusion_accepted:u64, fusion_rejected:u64, fusion_deferred:u64,')
    text = once(text, 'batches:0,max_batch:0,deadline_yields:0};',
        'batches:0,max_batch:0,deadline_yields:0,\n            fuse_own:false,fusion_probes:0,fusion_accepted:0,fusion_rejected:0,fusion_deferred:0};')
    text = once(text, 'let next=apply_move_to_setup(&prev,from,to,role_from_int(p));',
        'let mut next=apply_move_to_setup(&prev,from,to,role_from_int(p));')
    text = once(text, '''            if compatible {
                if endpoint+1==self.events.len(){self.add_output(pack(&next));self.completions+=1;}
                else{self.add_input(pack(&next),endpoint+1,0);}
            }''', FUSED.rstrip())
    text = once(text, '    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {',
        METHODS+'\n    fn scheduling_stats(&self)->(u64,u64,u64,usize,usize) {')
    return text
