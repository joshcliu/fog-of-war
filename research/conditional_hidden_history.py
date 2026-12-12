"""Offline Gibbs updates of a hidden trajectory conditioned on one player's complete history."""
from collections import Counter
from math import exp, log
from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.private_history_resets import legal_menu


class PrivateTrainingGame:
    def __init__(self, frames, ply, side):
        self.white = side == "white"
        self.actions = tuple(f["move"] for f in frames[1:ply+1])
        self.views = tuple(f[side] for f in frames[:ply+1])
        self.own_menus = {}
        board = FowBoard()
        for step in range(ply+1):
            assert observation(board,self.white) == self.views[step]
            if board.turn == self.white:
                self.own_menus[step] = legal_menu(board)
            if step < ply:
                board.push_uci(self.actions[step])
        self.enemy_plies = [i for i in range(ply) if i not in self.own_menus]
        self.clock = frames[ply]["clocks"][int(not self.white)]

    def prefix(self, moves, stop):
        board = FowBoard()
        reps = Counter({position_key(board):1})
        for move in moves[:stop]:
            board.push_uci(move)
            reps[position_key(board)] += 1
        return board,reps

    def conditional(self, moves, site):
        """Only the replacement and suffix vary. Opponent move counts determine the relative path mass."""
        first, counts = self.prefix(moves,site)
        assert first.turn != self.white
        alternatives = []
        for proposal in fow_moves(first):
            board = first.copy(stack=False)
            reps = counts.copy()
            board.push(proposal)
            reps[position_key(board)] += 1
            log_mass = 0.
            # The uniform first enemy move probability is the same for every alternative.
            for step in range(site+1,len(moves)+1):
                if observation(board,self.white) != self.views[step] or outcome(board,reps):
                    break
                menu = legal_menu(board)
                if board.turn == self.white and menu != self.own_menus[step]:
                    break
                if step == len(moves):
                    alternatives.append((proposal.uci(),log_mass,board.fen(en_passant="fen",promoted=True)))
                    break
                if moves[step] not in menu:
                    break
                if board.turn != self.white:
                    log_mass -= log(len(menu))
                board.push_uci(moves[step])
                reps[position_key(board)] += 1
        if moves[site] not in {move for move,_,_ in alternatives}:
            raise ValueError("the current compatible trajectory was rejected by its Gibbs update")
        return alternatives

    def sample(self, rng, sweeps):
        moves = list(self.actions)
        paths, boards = [], []
        changed = 0
        for _ in range(sweeps):
            sites = list(self.enemy_plies)
            rng.shuffle(sites)
            for site in sites:
                options = self.conditional(moves,site)
                offset = max(value for _,value,_ in options)
                weights = [exp(value-offset) for _,value,_ in options]
                chosen,_,fen = rng.choices(options,weights=weights,k=1)[0]
                changed += int(chosen != moves[site])
                moves[site] = chosen
                paths.append(tuple(moves))
                boards.append(fen)
        return paths,boards,changed
