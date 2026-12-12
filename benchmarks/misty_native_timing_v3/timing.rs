//! Diagnostic-only phase counters. Off by default; no allocation in timed spans.
use pyo3::prelude::*;
use std::cell::{Cell, RefCell};
use std::time::{Instant, SystemTime, UNIX_EPOCH};
const N: usize = 16;
const LABELS: [&str; N] = ["expand.body", "expand.generate", "expand.apply", "expand.observe",
    "expand.intern", "expand.append", "belief.advance.body", "belief.transfer",
    "belief.take", "belief.generate", "belief.successors", "belief.insert_input",
    "belief.insert_output", "belief.sample.body", "belief.append.body", "fixture"];
#[derive(Clone, Copy, Default)]
struct Meter { calls: u64, total: u64, maximum: u64 }
#[derive(Clone, Copy, Default)]
struct Event { phase: usize, nanos: u64, epoch_nanos: u64 }
struct Counters { meters: [Meter; N], events: [Event; 64], used: usize, dropped: u64 }
impl Default for Counters {
    fn default() -> Self { Self { meters: [Meter::default(); N], events: [Event::default(); 64], used: 0, dropped: 0 } }
}
thread_local! {
    static ENABLED: Cell<bool> = const { Cell::new(false) };
    static COUNTERS: RefCell<Option<Box<Counters>>> = const { RefCell::new(None) };
}
pub struct Span { phase: usize, start: Option<Instant> }
impl Span {
    pub fn new(phase: usize) -> Self {
        Self { phase, start: ENABLED.with(|e| e.get()).then(Instant::now) }
    }
}
impl Drop for Span {
    fn drop(&mut self) {
        if let Some(start) = self.start {
            let nanos = start.elapsed().as_nanos().min(u64::MAX as u128) as u64;
            COUNTERS.with(|c| {
                let mut storage = c.borrow_mut();
                let c = storage.as_mut().expect("enabled timers initialized");
                let m = &mut c.meters[self.phase];
                m.calls += 1; m.total += nanos; m.maximum = m.maximum.max(nanos);
                if nanos >= 10_000_000 {
                    if c.used < c.events.len() {
                        let i = c.used;
                        c.events[i] = Event { phase: self.phase, nanos, epoch_nanos:
                            SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos() as u64 };
                        c.used += 1;
                    } else { c.dropped += 1; }
                }
            });
        }
    }
}
#[pyfunction]
pub fn native_timing_enable(enabled: bool) {
    // One allocation before entering any timed body; avoid a large static TLS block.
    if enabled {
        COUNTERS.with(|c| { let mut c = c.borrow_mut(); if c.is_none() { *c = Some(Box::new(Counters::default())); } });
    }
    ENABLED.with(|e| e.set(enabled));
}
#[pyfunction]
#[allow(clippy::type_complexity)]
pub fn native_timing_drain() -> (Vec<(&'static str, u64, u64, u64)>, Vec<(&'static str, u64, u64)>, u64) {
    // Leave accounting off while Python receives the diagnostic output.
    ENABLED.with(|e| e.set(false));
    let c = COUNTERS.with(|c| match c.borrow_mut().as_mut() {
        Some(storage) => std::mem::take(&mut **storage), None => Counters::default(),
    });
    let meters = c.meters.iter().enumerate().filter(|(_, m)| m.calls > 0)
        .map(|(i, m)| (LABELS[i], m.calls, m.total, m.maximum)).collect();
    let events = c.events[..c.used].iter().map(|e| (LABELS[e.phase], e.nanos, e.epoch_nanos)).collect();
    (meters, events, c.dropped)
}
#[pyfunction]
pub fn native_timing_fixture() {
    let _span = Span::new(15);
    let mut data=Vec::<u8>::with_capacity(1024);data.push(7);
    std::hint::black_box(&data);data.reserve(8192);std::hint::black_box(&data);
    std::thread::sleep(std::time::Duration::from_millis(20));
}

// Same allocator and allocation requests. Only diagnostic wall-time bookkeeping
// is added; disabled by default. No replacement allocator or purge tuning.
use std::alloc::{GlobalAlloc, Layout};
const ALLOCATOR_BASE: usize = 0; // filled by the source builder
pub struct TimedAllocator;
fn allocation_start() -> Option<Instant> {
    ENABLED.try_with(|e| e.get()).unwrap_or(false).then(Instant::now)
}
fn allocation_end(phase: usize, start: Option<Instant>) {
    let Some(start) = start else { return; };
    let nanos = start.elapsed().as_nanos().min(u64::MAX as u128) as u64;
    // Teardown and any recorder reentry must never change allocator behavior.
    let _ = COUNTERS.try_with(|storage| {
        let Ok(mut storage) = storage.try_borrow_mut() else { return; };
        let Some(c) = storage.as_mut() else { return; };
        let m = &mut c.meters[phase];
        m.calls += 1; m.total += nanos; m.maximum = m.maximum.max(nanos);
        if nanos >= 10_000_000 {
            if c.used < c.events.len() {
                let i=c.used;
                c.events[i]=Event{phase,nanos,epoch_nanos:
                    SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos() as u64};
                c.used+=1;
            } else { c.dropped+=1; }
        }
    });
}
unsafe impl GlobalAlloc for TimedAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        let start=allocation_start();
        let p=unsafe { mimalloc::MiMalloc.alloc(layout) };
        allocation_end(ALLOCATOR_BASE,start);p
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        let start=allocation_start();
        unsafe { mimalloc::MiMalloc.dealloc(ptr,layout); }
        allocation_end(ALLOCATOR_BASE+1,start);
    }
    unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, size: usize) -> *mut u8 {
        let start=allocation_start();
        let p=unsafe { mimalloc::MiMalloc.realloc(ptr,layout,size) };
        allocation_end(ALLOCATOR_BASE+2,start);p
    }
    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        let start=allocation_start();
        let p=unsafe { mimalloc::MiMalloc.alloc_zeroed(layout) };
        allocation_end(ALLOCATOR_BASE+3,start);p
    }
}
