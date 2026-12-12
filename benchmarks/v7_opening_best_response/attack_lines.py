"""Find short king captures against v7 and compile the attacker's private decisions."""
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import hashlib
from types import SimpleNamespace

from benchmarks.v6_live_forks import family as live
from benchmarks.v7_alias_attack.local_check import ROOT, referee
from benchmarks.v7_opening_best_response.study import controller


chess=referee.chess


class FrozenLine:
    def __init__(self, seat, table):
        self.state=hashlib.sha256(('v7-opening-v1/'+seat).encode()).digest()
        self.table=table
        self.decisions=[]

    def choose(self, views, previous, turn, native, menu):
        self.state=hashlib.sha256(self.state+('|'+previous+'|'+'|'.join(views)).encode()).digest()
        key=self.state.hex()
        selected=self.table.get(key,native)
        actual=selected if menu and selected in menu else native
        self.decisions.append((turn,key,native,actual))
        return actual


class RecordedActions:
    def __init__(self, actions):
        self.actions=actions

    def choose(self, views, previous, turn, native, menu):
        return self.actions[turn-1] if turn<=len(self.actions) else native


@dataclass
class Line:
    board: object
    moves: tuple
    views: tuple
    keys: tuple

    @classmethod
    def start(cls):
        board=referee.FowBoard()
        return cls(board,(),tuple((referee.observation(board,side),) for side in (True,False)),
                   (referee.position_key(board),))

    def play(self, move):
        board=self.board.copy(stack=False)
        board.push(board.parse_uci(move))
        views=tuple(h+(referee.observation(board,s),) for h,s in zip(self.views,(True,False),strict=True))
        return Line(board,self.moves+(move,),views,self.keys+(referee.position_key(board),))

    def outcome(self):
        return referee.outcome(self.board,Counter(self.keys))


class Target:
    def __init__(self, plan, seat, seed):
        self.side=seat
        self.cache={}
        self.brain=str(ROOT/plan['brain'])
        self.engine=str(ROOT/plan['engine'])
        self.seed=seed
        self.control=controller()

    def reply(self,line):
        offset=int(self.side=='black')
        views=line.views[offset]
        actions=line.moves[offset::2]
        assert len(views)==len(line.moves)+1 and len(line.moves)%2==offset
        key=(views,actions)
        if key in self.cache:
            return self.cache[key]
        args=SimpleNamespace(brain=self.brain,engine=self.engine,seed=self.seed,role='candidate',
                             rounds=4,laboratory=False,planner=RecordedActions(actions))
        with closing(live.Seat(self.control,args,self.side[0])) as seat:
            for ply in range(offset,len(views),2):
                row=seat.move(views[max(0,ply-1):ply+1],180.)
                if ply<len(line.moves):
                    assert row['move']==line.moves[ply]
        self.cache[key]=row['move']
        return row['move']


def priority(board, side):
    """Cheap offline beam order. Only a referee-confirmed king capture admits a plan."""
    king=board.king(not side)
    ring=chess.SquareSet(chess.BB_KING_ATTACKS[king])
    threats=board.attackers(side,king)
    covering=set()
    covered=0
    for square in ring:
        group=board.attackers(side,square)
        if group:
            covered+=1
            covering.update(group)
    support=sum(chess.square_distance(square,king)<=3 for square in covering)
    material=sum(value*(len(board.pieces(piece,side))-len(board.pieces(piece,not side)))
                 for piece,value in ((1,1),(2,3),(3,3),(4,5),(5,9)))
    return 4*len(threats)+covered+len(covering)+.5*support+.65*material


def diverse(ranked, width, seat, cap):
    counts=Counter()
    keep=[]
    for value,line in sorted(ranked,key=lambda x:(-x[0],x[1].moves)):
        opener=line.moves[seat]
        if counts[opener]>=cap:
            continue
        counts[opener]+=1
        keep.append(line)
        if len(keep)==width:
            break
    return keep


def compile_line(line, seat):
    side=('white','black')[seat]
    table={}
    lookup=FrozenLine(side,table)
    for ply in range(seat,len(line.moves),2):
        frames=line.views[seat][max(0,ply-1):ply+1]
        last=line.moves[ply-2] if ply>=2 else '-'
        lookup.choose(frames,last,ply//2+1,'-',None)
        table[lookup.state.hex()]=line.moves[ply]
    return table


def discover(plan,seat,first,seed):
    us=(seat==0)
    target=Target(plan,('black','white')[seat],seed)
    start=Line.start()
    if seat==1:
        start=start.play(first)
    frontier=[start]
    wins=[]
    seen_plans=set()
    levels=[]
    for depth in range(1,plan['depth']+1):
        priced=[]
        for route in frontier:
            assert route.board.turn==us
            for m in referee.fow_moves(route.board):
                child=route.play(m.uci())
                if child.outcome() is None:
                    priced.append((priority(child.board,us),child))
        selected=diverse(priced,plan['proposals'],seat,plan['proposalPerOpener'])
        live_routes=[]
        for setup in selected:
            reply=target.reply(setup)
            end=setup.play(reply)
            result=end.outcome()
            if result is None:
                live_routes.append((priority(end.board,us),end))
            elif result==(('1-0' if us else '0-1'),'King capturable'):
                # Keep different early plans available to assemble a single
                # policy across possible replies or opponent openings.
                strategy=end.moves[seat::2][:3]
                if strategy not in seen_plans:
                    seen_plans.add(strategy)
                    wins.append(dict(moves=end.moves,table=compile_line(end,seat),depth=depth,stream=first or 'native'))
        levels.append(dict(depth=depth,generated=len(priced),queried=len(selected),wins=len(wins),distinctRivalInputs=len(target.cache)))
        frontier=diverse(live_routes,plan['width'],seat,plan['perOpener'])
        if not frontier or len(wins)>=plan['perStream']:
            break
    return dict(wins=wins[:plan['perStream']],levels=levels)


def combinations(streams,limit):
    """Join private policies only when every shared information set has the same action."""
    bundles=[({},())]
    for stream in streams:
        updated=list(bundles)
        for base,lines in bundles:
            for win in stream['wins']:
                table=win['table']
                if all(k not in base or base[k]==v for k,v in table.items()):
                    updated.append((base|table,lines+(win,)))
        bundles=updated
    seen=set()
    choices=[]
    ranked=sorted((b for b in bundles if b[1]),key=lambda b:(-len(b[1]),sum(x['depth'] for x in b[1]),
                                                               tuple(tuple(x['moves']) for x in b[1])))
    for table,lines in ranked:
        identity=tuple(sorted(table.items()))
        if identity not in seen:
            choices.append(dict(table=table,lines=lines))
            seen.add(identity)
        if len(choices)==limit:
            break
    return choices
