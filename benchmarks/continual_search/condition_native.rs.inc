    /// Select history occurrences using only the player's three private views
    /// and actual committed action. Never deduplicate equal board positions.
    /// Native transition construction is independently audited against referee
    /// replay outside the decision clock; this read path never changes a tree.
    fn continual_condition(
        &self, roots: Vec<u32>, side: bool, own_key: u32,
        before: &str, after_own: &str, after_opponent: &str,
    ) -> PyResult<(Vec<u32>, Vec<u32>, usize, usize)> {
        use pyo3::exceptions::PyValueError;
        let fail = |s: &str| PyValueError::new_err(s.to_string());
        let valid_view = |s: &str| s.len()==64 && s.bytes().all(|b| b"?-PNBRQKpnbrqk".contains(&b));
        let promo=(own_key>>12)&7;
        if self.game!=GameKind::Chess || roots.is_empty() || own_key>>15!=0
            || own_key&63==(own_key>>6)&63 || ![0,2,3,4,5].contains(&promo)
            || !valid_view(before) || !valid_view(after_own) || !valid_view(after_opponent) {
            return Err(fail("invalid native private conditioning input"));
        }
        fn setup_of(node: &EqNode) -> PyResult<Setup> {
            match &node.pos {
                Some(NodePos::Chess(p)) => Ok(unpack(p)),
                _ => Err(PyValueError::new_err("conditioning requires native chess positions")),
            }
        }
        fn private_view(setup: &Setup, side: bool) -> [u8;64] {
            let color=if side {Color::White} else {Color::Black};
            let mut observer=setup.clone();
            if observer.turn!=color {observer.ep_square=None;}
            observer.turn=color;
            // Match the course's observation: own pieces plus destinations of
            // FOW pseudo-legal moves, including the EP victim square.
            let mut visible=observer.board.by_color(color).0;
            for (f,t,_) in gen_fow_pseudo_legal_moves_pychess_order(&observer) {
                visible |= 1u64<<t;
                let from=Square::new(f as u32);let to=Square::new(t as u32);
                if observer.ep_square==Some(to) && observer.board.piece_at(from)==Some(color.pawn())
                    && observer.board.piece_at(to).is_none() && f%8!=t%8 {
                    visible |= 1u64 << if side {t-8} else {t+8};
                }
            }
            let mut out=[b'?';64];
            for sq in 0..64u32 {
                if visible & (1u64<<sq)==0 {continue;}
                out[sq as usize]=match setup.board.piece_at(Square::new(sq)) {
                    None => b'-',
                    Some(piece) => {
                        let symbol=match piece.role {Role::Pawn=>b'P',Role::Knight=>b'N',Role::Bishop=>b'B',Role::Rook=>b'R',Role::Queen=>b'Q',Role::King=>b'K'};
                        if piece.color==Color::White {symbol} else {symbol.to_ascii_lowercase()}
                    }
                };
            }
            out
        }
        let mut seen=FxHashSet::default();let mut current=Vec::new();let mut frontier=Vec::new();
        let mut own_matches=0;let mut reply_candidates=0;
        for &rid in &roots {
            if !seen.insert(rid) {return Err(fail("duplicate current root"));}
        }
        for rid in roots {
            let root=self.nodes.get(rid as usize).ok_or_else(||fail("invalid current root"))?;
            let setup=setup_of(root)?;
            if root.to_move_white!=side || private_view(&setup,side)!=before.as_bytes() {
                return Err(fail("current root contradicts previous private view"));
            }
            if root.child_keys.len()!=root.child_nodes.len() {return Err(fail("invalid native child layout"));}
            for (&key,&cid) in root.child_keys.iter().zip(root.child_nodes.iter()) {
                if cid<=rid || !seen.insert(cid) {return Err(fail("overlapping native history paths"));}
                let child=self.nodes.get(cid as usize).ok_or_else(||fail("invalid native child"))?;
                if child.child_keys.len()!=child.child_nodes.len() || child.to_move_white==side {
                    return Err(fail("invalid native reply layer"));
                }
                for &nid in &child.child_nodes {
                    if nid<=cid || nid as usize>=self.nodes.len() || !seen.insert(nid) {
                        return Err(fail("overlapping native reply paths"));
                    }
                    frontier.push(nid);
                }
                let from=key&63;let to=(key>>6)&63;let home=if side {0} else {56};
                let canonical=if from==home+4 && (to==home || to==home+7)
                    && setup.board.king_of(if side {Color::White} else {Color::Black})==Some(Square::new(from)) {
                    mk_move_key(from as u8,(home+if to==home {2} else {6}) as u8,0)
                } else {key};
                if canonical!=own_key {continue;}
                own_matches+=1;
                if private_view(&setup_of(child)?,side)!=after_own.as_bytes() {continue;}
                for &nid in &child.child_nodes {
                    reply_candidates+=1;
                    let reply=&self.nodes[nid as usize];
                    if reply.to_move_white!=side {return Err(fail("reply has wrong acting player"));}
                    if private_view(&setup_of(reply)?,side)==after_opponent.as_bytes() {current.push(nid);}
                }
            }
        }
        current.sort_unstable();frontier.sort_unstable();
        Ok((current,frontier,own_matches,reply_candidates))
    }
