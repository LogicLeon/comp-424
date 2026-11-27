"""Student agent: edit ONLY this file."""
from agents.agent import Agent
from store import register_agent
from helpers import (Move, get_valid_moves, execute_move, check_winner,
                     check_endgame, random_move, copy_state, top_view,
                     state_key, LINES)
from constants import *
import numpy as np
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

    # ---------- setup ----------
    def _init_lines(self, board):
        owners = top_view(board)[0]
        blocked = {(r, c) for r in range(BOARD_SIZE) for c in range(BOARD_SIZE)
                   if owners[r][c] == OBSTACLE}
        self.live_lines = [tuple(l) for l in LINES[WIN_LENGTH]
                           if not any(cell in blocked for cell in l)]

    # ---------- evaluation (score from `player`'s point of view) ----------
    def evaluate(self, board, reserves, player):
        owners = top_view(board)[0].tolist()
        opp = 3 - player
        score = 0
        for line in self.live_lines:
            ours = theirs = 0
            for r, c in line:
                o = owners[r][c]
                if o == player:
                    ours += 1
                elif o == opp:
                    theirs += 1
            if theirs == 0:
                score += LINE_W[ours]
            elif ours == 0:
                score -= LINE_W[theirs]
        return score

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
        opp = 3 - player
        moves = get_valid_moves(board, reserves, player)
        children = []
        for mv in moves:
            b, r = copy_state(board, reserves)
            execute_move(b, r, player, mv)
            w = check_winner(b, player)
            if w == player:
                return mv, [], moves
            if w == opp:              # move uncovers an opponent line: loses
                continue
            children.append((self.evaluate(b, r, player), mv, b, r))
        children.sort(key=lambda t: t[0], reverse=True)
        return None, children, moves

    # ---------- search ----------
    def negamax(self, board, reserves, depth, alpha, beta, player, deadline, ply):
        if time.perf_counter() >= deadline:
            raise TimeoutError
        if depth <= 0:
            return self.evaluate(board, reserves, player)

        orig_alpha = alpha
        key = None
        tt_move = None
        if depth >= 2:
            key = state_key(board, reserves, player)
            e = self.tt.get(key)
            if e is not None:
                e_depth, flag, val, tt_move = e
                if e_depth >= depth:
                    val = self._from_tt(val, ply)
                    if flag == TT_EXACT:
                        return val
                    if flag == TT_LOWER:
                        alpha = max(alpha, val)
                    else:
                        beta = min(beta, val)
                    if alpha >= beta:
                        return val

        win_move, children, moves = self.expand(board, reserves, player)
        if win_move is not None:
            return MATE - (ply + 1)
        if not moves:
            return -(MATE - ply) if ALLOW_MOVES else 0
        if not children:              # every move loses at once
            return -(MATE - (ply + 1))
        if depth == 1:
            return children[0][0]     # children are sorted best-first

        if tt_move is not None:
            for i, c in enumerate(children):
                if c[1] == tt_move:
                    children.insert(0, children.pop(i))
                    break

        best = -INF
        best_move = None
        for _, mv, b, r in children:
            v = -self.negamax(b, r, depth - 1, -beta, -alpha,
                              3 - player, deadline, ply + 1)
            if v > best:
                best = v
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
        self.root_best = best_move
        for s, mv, b, r in children:
            if depth == 1:
                v = s
            else:
                v = -self.negamax(b, r, depth - 1, -beta, -alpha,
                                  3 - player, deadline, 1)
            if v > best_score:
                best_score = v
                best_move = mv
                self.root_best = mv
            if best_score > alpha:
                alpha = best_score
        return best_move, best_score

    # ---------- entry point ----------
    def step(self, board, reserves, player, opponent):
        start = time.perf_counter()
        deadline = start + STEP_TIME_LIMIT - TIME_MARGIN

        if self.live_lines is None:
            self._init_lines(board)

        win_move, children, moves = self.expand(board, reserves, player)
        if win_move is not None:
            return win_move
        if not children:
            return moves[0] if moves else random_move(board, reserves, player)

        best_move = children[0][1]
        depth = 1
        while depth <= 40 and time.perf_counter() < deadline:
            try:
                candidate, score = self.search_root(children, player, depth, deadline)
                best_move = candidate
                # best move first in the next iteration
                for i, c in enumerate(children):
                    if c[1] == candidate:
                        children.insert(0, children.pop(i))
                        break
                if abs(score) > MATE_BOUND:
                    break
                depth += 1
            except TimeoutError:
                if self.root_best is not None and depth > 1:
                    best_move = self.root_best
                break
        return best_move