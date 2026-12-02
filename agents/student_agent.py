"""Student agent: edit ONLY this file."""
from agents.agent import Agent
from store import register_agent
from helpers import (get_valid_moves, execute_move, random_move,
                     copy_state, top_view, state_key, check_winner)
from constants import (ALLOW_MOVES, BOARD_SIZE, OBSTACLE, EMPTY, NUM_SIZES,SMALL, MEDIUM, LARGE, STEP_TIME_LIMIT, WIN_LENGTH)
import time


MATE = 1_000_000
MATE_BOUND = MATE - 1000
INF = float("inf")
LINE_W = [0, 1, 10, 100, 10000]
TT_EXACT, TT_LOWER, TT_UPPER = 0, 1, 2
TT_MAX = 300_000
TIME_MARGIN = 0.6


@register_agent("student_agent")          # do not change this string
class StudentAgent(Agent):
    def __init__(self):
        super().__init__()
        self.name = "StudentAgent"
        self.live_lines = None
        self.tt = {}
        self.root_best = None
        

    # ---------- setup ----------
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

    # ---------- evaluation ----------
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
    def important_lines(self, owners, sizes):
            lines = []
            for r in range(BOARD_SIZE):
                lines.append([(r, c,owners[r][c], sizes[r][c]) for c in range(BOARD_SIZE)])
            for c in range(BOARD_SIZE):
                lines.append([(r, c,owners[r][c], sizes[r][c])for r in range(BOARD_SIZE)])
            lines.append([(i, i,owners[i][i], sizes[i][i]) for i in range(BOARD_SIZE)])
            lines.append([(i, BOARD_SIZE-1-i,owners[i][BOARD_SIZE-1-i], sizes[i][BOARD_SIZE-1-i]) for i in range(BOARD_SIZE)])
            return lines
    def available_pieces(self, owners, sizes, reserves, player, line):
        available = []
        #pieces in reserves
        for size in range(NUM_SIZES):
            available.extend([size] * int(reserves[player, size]))
        line_cells = {(r, c) for r, c, _, _ in line}
        #pieces on the board that we can move without losing
        for r in range(BOARD_SIZE):
            for c in range(BOARD_SIZE):
                if owners[r][c] == player and (r, c) not in line_cells:
                    # not counting pieces of our current line not making a piece move that its moving causes a loss
                    available.append(int(sizes[r][c]))
        return available
    
    def evaluate(self, board, reserves, player):

        dist_w = {1: 1000, 2:750, 3:250, 4:0}
        size_w = {SMALL: 1, MEDIUM: 7, LARGE:14}
        score_us = 0
        score_ops = 0
        threats_us = 0
        threats_ops =0
        opp = 3 - player
        owners, sizes = top_view(board)
        owners = owners.tolist()
        sizes = sizes.tolist()

        lines = self.important_lines(owners, sizes)
        for line in lines:
            for current_player in (player, opp):
                strength = 0
                reqs = []
                #calculate current strength and missing piece we need
                for r, c, owner, size in line:
                    if owner == current_player:
                        strength += size_w[size]
                    elif owner == OBSTACLE:
                        reqs = None
                        break
                    elif owner == EMPTY:
                        reqs.append(SMALL)
                    else:
                        # need bigger size ot fill the place if not possible then not a good state
                        need_size = size + 1
                        if need_size >= NUM_SIZES:
                            reqs = None
                            break
                        reqs.append(need_size)
                #line cannot get compeleted
                if reqs is None:
                    continue
                missing = len(reqs)
                if missing == 0:
                    continue
                if missing >= WIN_LENGTH:
                    continue
                # getting pieces that we can move either from reserves or from the board
                available = self.available_pieces(owners,sizes, reserves, current_player, line)
                #matching larger reqs with larger available pieces
                reqs.sort(reverse=True)
                available.sort()
                matched = 0
                for required in reqs:
                    for i in range(len(available)):
                        if available[i] >= required:
                            matched +=1
                            available.pop(i)
                            break
                ratio = matched/missing
                #line is only requiring one piece to complete and we have a piece that can
                if missing ==1 and matched==1:
                    if current_player == player:
                        threats_us +=1
                    else:
                        threats_ops +=1
                score = dist_w[missing] * (strength+1) * ratio
                if current_player == player:
                    score_us += score
                else:
                    score_ops+=score
        if threats_us >= 1:
            score_us += 10000
        elif threats_ops >= 2:
            score_ops += 10000
        return score_us - score_ops
        
    
        



    # ---------- mate-score helpers for the transposition table ----------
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

    # ---------- move generation ----------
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

    # ---------- search ----------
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

                score = -self.evaluate(b, r, 3 - player)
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
    
    # ---------- entry point ----------
    def step(self, board, reserves, player, opponent):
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