"""Coalesce repeated clique scans without changing knowledge distances."""
def patch(lib):
    text=lib.read_text()
    def section(start,end):
        a=text.index(start);b=text.index(end,a);return text[a:b]
    entry=section('    fn set_kluss_keep_from(', '    /// Drop the KLUSS filter;')
    full=section('    fn kluss_full_rebuild(', '    /// Lever 3: fold nodes')
    inc=section('    fn kluss_incremental_update(', '    /// BFS the tree from')
    compute=section('    fn compute_knowledge_distances(', '\n}\n\n// ---------------------------------------------------------------------------\n// PEnumState')
    for old,new in [('set_kluss_keep_from','set_kluss_keep_from_coalesced'),
                    ('kluss_full_rebuild','kluss_full_rebuild_coalesced'),
                    ('kluss_incremental_update','kluss_incremental_update_coalesced'),
                    ('compute_knowledge_distances','compute_knowledge_distances_coalesced')]:
        entry=entry.replace(old,new);full=full.replace(old,new);inc=inc.replace(old,new);compute=compute.replace(old,new)
    # Full BFS is FIFO with unit edges. The first reached node in an observation
    # bucket has its minimum distance. Scanning that bucket once discovers all
    # peers at that distance+1; later scans cannot improve their distances.
    anchor='        while let Some(u) = q.pop_front() {'
    assert compute.count(anchor)==1
    compute=compute.replace(anchor, '        let mut scanned_white: FxHashSet<u64> = FxHashSet::default();\n'
        '        let mut scanned_black: FxHashSet<u64> = FxHashSet::default();\n'+anchor)
    for color,hist in [('white','hist_w'),('black','hist_b')]:
        old=f'            if let Some(peers) = by_{color}.get(&{hist}) {{'
        assert compute.count(old)==1
        compute=compute.replace(old, f'            if let Some(peers) = by_{color}.get(&{hist}).filter(|_| scanned_{color}.insert({hist})) {{')
    # Incremental initial distances need not be FIFO-ordered. Rescan a bucket
    # whenever a STRICTLY LOWER distance is emitted; suppress only equal/worse
    # emissions. All new members are appended before this propagation phase.
    anchor='        while let Some(u) = queue.pop_front() {'
    assert inc.count(anchor)==1
    inc=inc.replace(anchor, '        let mut emitted_white: FxHashMap<u64,u32> = FxHashMap::default();\n'
        '        let mut emitted_black: FxHashMap<u64,u32> = FxHashMap::default();\n'+anchor)
    for color,hist in [('white','hist_w'),('black','hist_b')]:
        old=f'            if let Some(peers) = self.kluss_by_{color}.get(&{hist}) {{'
        assert inc.count(old)==1
        inc=inc.replace(old, f'''            let improve_{color} = emitted_{color}.get(&{hist}).map_or(true, |&old| new_d < old);
            if improve_{color} {{ emitted_{color}.insert({hist}, new_d); }}
            if let Some(peers) = self.kluss_by_{color}.get(&{hist}).filter(|_| improve_{color}) {{''')
    # Add methods alongside originals. The default call path remains byte-for-byte.
    text=text.replace('    /// Drop the KLUSS filter;',entry+'    /// Drop the KLUSS filter;',1)
    anchor='    /// Full rebuild of kluss_dist + kluss_by_white + kluss_by_black from'
    assert text.count(anchor)==1
    text=text.replace(anchor,full+inc+compute+'\n'+anchor,1)
    lib.write_text(text)
