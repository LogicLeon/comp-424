"""Student agent: edit ONLY this file."""
from agents.agent import Agent
from store import register_agent
from helpers import (get_valid_moves, execute_move, random_move,
                     copy_state, top_view, state_key, check_winner)
from constants import (ALLOW_MOVES, BOARD_SIZE, OBSTACLE, EMPTY, NUM_SIZES,SMALL, MEDIUM, LARGE, STEP_TIME_LIMIT, WIN_LENGTH)
from helpers import (get_valid_moves, execute_move, random_move,
                     copy_state, top_view, state_key)
from constants import ALLOW_MOVES, BOARD_SIZE, OBSTACLE, STEP_TIME_LIMIT, WIN_LENGTH
import time


MATE = 1_000_000
MATE_BOUND = MATE - 1000
INF = float("inf")
LINE_W = [0, 1, 10, 100, 10000]
TT_EXACT, TT_LOWER, TT_UPPER = 0, 1, 2
TT_MAX = 300_000
TIME_MARGIN = 0.4


@register_agent("student_agent")          # do not change this string
class StudentAgent(Agent):
    def __init__(self):
        super().__init__()
        self.name = "StudentAgent"
        self.live_lines = None
        self.tt = {}
        self.root_best = None
        

    # setup 
    def _init_lines(self, board):
        owners = top_view(board)[0]
        lines = []
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
                    cells = [
                        (r + i * dr, c + i * dc)
                        for i in range(WIN_LENGTH)
                    ]

                    if all(0 <= rr < BOARD_SIZE and
                           0 <= cc < BOARD_SIZE
                           for rr, cc in cells):
                        lines.append(cells)

        # Skip lines that contain the obstacle
        self.live_lines = [
            tuple(cells) for cells in lines
            if not any(owners[rr][cc] == OBSTACLE for rr, cc in cells)
        ]

    # evaluation 
    def scan(self, board, player):
        """Return (score for player, player_has_line, opponent_has_line)."""
        owners = top_view(board)[0].tolist()
        opp = 3 - player
        score = 0
        mine = theirs_line = False

        for line in self.live_lines:
            ours = theirs = 0
            for r, c in line:
                owner = owners[r][c]
                if owner == player:
                    ours += 1
                elif owner == opp:
                    theirs += 1

            if theirs == 0:
                score += LINE_W[ours]
                if ours == WIN_LENGTH:
                    mine = True
            elif ours == 0:
                score -= LINE_W[theirs]
                if theirs == WIN_LENGTH:
                    theirs_line = True

        return score, mine, theirs_line

    def evaluate(self, board, reserves, player):
        return self.scan(board, player)[0]

    # mate-score helpers for the transposition table 
    @staticmethod
    def _to_tt(v, ply):
        if v > MATE_BOUND:
            return v + ply
        if v < -MATE_BOUND:
            return v - ply
        return v

    @staticmethod
    def _from_tt(v, ply):
        if v > MATE_BOUND:
            return v - ply
        if v < -MATE_BOUND:
            return v + ply
        return v

    # move generation 
    def expand(self, board, reserves, player):
        """Return (winning_move or None, scored children sorted best-first, all moves)."""
        moves = get_valid_moves(board, reserves, player)
        children = []

        for mv in moves:
            b, r = copy_state(board, reserves)
            execute_move(b, r, player, mv)
            score, mine, theirs = self.scan(b, player)

            # An uncovered opponent line takes priority
            if theirs:
                continue
            if mine:
                return mv, [], moves

            children.append((score, mv, b, r))

        children.sort(key=lambda child: child[0], reverse=True)
        return None, children, moves

    # search 
    def negamax(self, board, reserves, depth, alpha, beta,
                player, deadline, ply):
        if time.perf_counter() >= deadline:
            raise TimeoutError
        if depth <= 0:
            return self.evaluate(board, reserves, player)

        # At depth one, score moves directly and cut off when beta is met
        if depth == 1:
            moves = get_valid_moves(board, reserves, player)
            if not moves:
                return -(MATE - ply) if ALLOW_MOVES else 0

            # If every move uncovers an opponent win, we lose next ply
            best = -(MATE - (ply + 1))

            for mv in moves:
                if time.perf_counter() >= deadline:
                    raise TimeoutError

                b, r = copy_state(board, reserves)
                execute_move(b, r, player, mv)
                score, mine, theirs = self.scan(b, player)

                if theirs:
                    continue
                if mine:
                    return MATE - (ply + 1)

                if score > best:
                    best = score
                    if best >= beta:
                        return best

            return best

        orig_alpha = alpha
        key = state_key(board, reserves, player)
        tt_move = None
        entry = self.tt.get(key)

        if entry is not None:
            entry_depth, flag, value, tt_move = entry
            if entry_depth >= depth:
                value = self._from_tt(value, ply)
                if flag == TT_EXACT:
                    return value
                if flag == TT_LOWER:
                    alpha = max(alpha, value)
                else:
                    beta = min(beta, value)
                if alpha >= beta:
                    return value

        win_move, children, moves = self.expand(board, reserves, player)
        if win_move is not None:
            return MATE - (ply + 1)
        if not moves:
            return -(MATE - ply) if ALLOW_MOVES else 0
        if not children:
            return -(MATE - (ply + 1))

        if tt_move is not None:
            for i, child in enumerate(children):
                if child[1] == tt_move:
                    children.insert(0, children.pop(i))
                    break

        best = -INF
        best_move = None
        for _, mv, b, r in children:
            value = -self.negamax(
                b, r, depth - 1, -beta, -alpha,
                3 - player, deadline, ply + 1
            )
            if value > best:
                best = value
                best_move = mv
            if best > alpha:
                alpha = best
            if alpha >= beta:
                break

        if best <= orig_alpha:
            flag = TT_UPPER
        elif best >= beta:
            flag = TT_LOWER
        else:
            flag = TT_EXACT

        if len(self.tt) >= TT_MAX:
            self.tt.clear()

        self.tt[key] = (depth, flag, self._to_tt(best, ply), best_move)
        return best

    def search_root(self, children, player, depth, deadline):
        alpha = -INF
        beta = INF
        best_score = -INF
        best_move = children[0][1]
        self.root_best = None

        for score, mv, b, r in children:
            if time.perf_counter() >= deadline:
                raise TimeoutError
            if depth == 1:
                value = score
            else:
                value = -self.negamax(
                    b, r, depth - 1, -beta, -alpha,
                    3 - player, deadline, 1
                )

            if value > best_score:
                best_score = value
                best_move = mv
            if best_score > alpha:
                alpha = best_score

            self.root_best = best_move

        return best_move, best_score
    
    # entry point 
    def step(self, board, reserves, player, opponent):
        """Choose a move using iterative deepening with alpha-beta pruning."""
        """Choose a move using iterative deepening with alpha-beta pruning."""
        start = time.perf_counter()
        deadline = start + STEP_TIME_LIMIT - TIME_MARGIN

        if self.live_lines is None:
            self._init_lines(board)

        win_move, children, moves = self.expand(board, reserves, player)
        if win_move is not None:
            return win_move
        if not children:
            return moves[0] if moves else random_move(board, reserves, player)

        if len(children) == 1:
            return children[0][1]

        # Keep a legal fallback until a search finishes
        best_move = children[0][1]
        depth = 1

        while depth <= 40 and time.perf_counter() < deadline:
            try:
                candidate, score = self.search_root(
                    children, player, depth, deadline
                )
                best_move = candidate

                # Search this move first at the next depth
                for i, child in enumerate(children):
                    if child[1] == candidate:
                        children.insert(0, children.pop(i))
                        break

                if abs(score) > MATE_BOUND:
                    break
                depth += 1

            except TimeoutError:
                if depth > 1 and self.root_best is not None:
                    best_move = self.root_best
                break

        return best_move
        deadline = start + STEP_TIME_LIMIT - TIME_MARGIN

        if self.live_lines is None:
            self._init_lines(board)

        win_move, children, moves = self.expand(board, reserves, player)
        if win_move is not None:
            return win_move
        if not children:
            return moves[0] if moves else random_move(board, reserves, player)

        if len(children) == 1:
            return children[0][1]

        # Keep a legal fallback until a search finishes
        best_move = children[0][1]
        depth = 1

        while depth <= 40 and time.perf_counter() < deadline:
            try:
                candidate, score = self.search_root(
                    children, player, depth, deadline
                )
                best_move = candidate

                # Search this move first at the next depth
                for i, child in enumerate(children):
                    if child[1] == candidate:
                        children.insert(0, children.pop(i))
                        break

                if abs(score) > MATE_BOUND:
                    break
                depth += 1

            except TimeoutError:
                if depth > 1 and self.root_best is not None:
                    best_move = self.root_best
                break

        return best_move