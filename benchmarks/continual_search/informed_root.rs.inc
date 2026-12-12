    /// Add a newly sampled current world. We retain OUR history identity but
    /// give the opponent a new singleton identity (paper C.1 approximation).
    /// No retained node is relabelled. All validation precedes any mutation.
    #[pyo3(signature = (fen, reference, opponent_history))]
    fn add_informed_root(
        &mut self, fen: &str, reference: Option<u32>, opponent_history: u64,
    ) -> PyResult<u32> {
        if !matches!(self.game, GameKind::Chess) || !self.private_castling {
            return Err(pyo3::exceptions::PyValueError::new_err("informed root requires chess/private castling"));
        }
        let setup = parse_fen_lenient(fen)?;
        let side = setup.turn == Color::White;
        if setup.board.king_of(Color::White).is_none() || setup.board.king_of(Color::Black).is_none() {
            return Err(pyo3::exceptions::PyValueError::new_err("current world must contain both kings"));
        }
        let own_history = match reference {
            Some(id) => {
                let node = self.nodes.get(id as usize).ok_or_else(||
                    pyo3::exceptions::PyValueError::new_err("missing current reference"))?;
                let original = match &node.pos {
                    Some(NodePos::Chess(p)) => unpack(p),
                    _ => return Err(pyo3::exceptions::PyValueError::new_err("reference has no chess state")),
                };
                let key = |s: &Setup| {
                    let w=s.board.by_color(Color::White).0;
                    let b=s.board.by_color(Color::Black).0;
                    let k=s.board.by_role(Role::King).0;
                    obs_key_core_for_color(s, side, w, b, k, w, b, k)
                };
                let home=if side {0xffu64} else {0xff00000000000000u64};
                let mut a=gen_fow_pseudo_legal_moves_pychess_order(&original);
                let mut b=gen_fow_pseudo_legal_moves_pychess_order(&setup);
                a.sort();b.sort();
                if node.to_move_white!=side || key(&setup)!=key(&original)
                    || (setup.castling_rights.0 & home)!=(original.castling_rights.0 & home) || a!=b {
                    return Err(pyo3::exceptions::PyValueError::new_err("new world contradicts current private information"));
                }
                if side {node.hist_white} else {node.hist_black}
            }
            None => {
                if !self.nodes.is_empty() {
                    return Err(pyo3::exceptions::PyValueError::new_err("nonempty engine requires current reference"));
                }
                private_castling_hist(0,&setup,side)
            }
        };
        if self.nodes.iter().any(|n| if side {n.hist_black==opponent_history} else {n.hist_white==opponent_history}) {
            return Err(pyo3::exceptions::PyValueError::new_err("opponent identity is not fresh"));
        }
        let infoset=self.intern_infoset(side,own_history);
        let id=self.nodes.len() as u32;
        self.nodes.push(EqNode {
            information_cost:0.0,cost_perspective:None,root_costs_set:false,
            to_move_white:side,is_terminal:false,leaf_value:0.0,terminal_val_white:0.0,
            infoset,child_keys:Vec::new(),child_nodes:Vec::new(),pos:Some(NodePos::Chess(pack(&setup))),
            hist_white:if side {own_history} else {opponent_history},
            hist_black:if side {opponent_history} else {own_history},
        });
        Ok(id)
    }
