"""Protocol v1 Gomoku AI: iterative-deepening minimax with alpha-beta pruning.

The module uses only the Python standard library and adapts every heuristic to
the board_size and win_length passed by the referee.
"""

from __future__ import annotations

import time

NAME = "Adaptive AlphaBeta"
EMPTY = 0
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
INF = 10 ** 15
WIN_SCORE = 10 ** 12


class SearchTimeout(Exception):
    pass


class GomokuAI:
    def __init__(self, player_id: int, board_size: int, win_length: int):
        self.player_id = player_id
        self.opponent = 3 - player_id
        self.n = board_size
        self.k = win_length
        self.deadline = 0.0

    def get_move(self, board, last_opponent_move, time_limit):
        empties = [(r, c) for r in range(self.n) for c in range(self.n) if board[r][c] == EMPTY]
        if not empties:
            return (0, 0)  # Referee never calls this on a full board.
        center = (self.n // 2, self.n // 2)
        if len(empties) == self.n * self.n:
            return center

        # Leave a margin for Python scheduling and the referee's watchdog.
        self.deadline = time.perf_counter() + max(0.01, time_limit * 0.88)
        candidates = self._candidates(board, limit=36)
        # Tactical checks are both strong and guarantee a sensible move if time is tiny.
        for move in candidates:
            if self._would_win(board, move, self.player_id):
                return move
        for move in candidates:
            if self._would_win(board, move, self.opponent):
                return move

        best_move = candidates[0] if candidates else empties[0]
        # Small boards benefit from an extra ply; large boards retain ample time margin.
        max_depth = 5 if self.n <= 9 else 3
        for depth in range(1, max_depth + 1):
            try:
                score, move = self._search_root(board, depth, best_move)
                if move is not None:
                    best_move = move
                if score >= WIN_SCORE // 2:
                    break
            except SearchTimeout:
                break
        return best_move

    def _check_time(self):
        if time.perf_counter() >= self.deadline:
            raise SearchTimeout

    def _search_root(self, board, depth, previous_best):
        alpha, beta = -INF, INF
        best_score, best_move = -INF, None
        moves = self._candidates(board, limit=30, preferred=previous_best)
        for move in moves:
            self._check_time()
            r, c = move
            board[r][c] = self.player_id
            if self._is_win(board, r, c, self.player_id):
                score = WIN_SCORE
            else:
                score = self._minimax(board, depth - 1, alpha, beta, self.opponent, move)
            board[r][c] = EMPTY
            if score > best_score:
                best_score, best_move = score, move
            alpha = max(alpha, best_score)
        return best_score, best_move

    def _minimax(self, board, depth, alpha, beta, player, last_move):
        self._check_time()
        if depth == 0:
            return self._evaluate(board)
        maximizing = player == self.player_id
        moves = self._candidates(board, limit=22)
        if not moves:
            return 0
        if maximizing:
            value = -INF
            for r, c in moves:
                board[r][c] = player
                if self._is_win(board, r, c, player):
                    score = WIN_SCORE + depth
                else:
                    score = self._minimax(board, depth - 1, alpha, beta, 3 - player, (r, c))
                board[r][c] = EMPTY
                value = max(value, score)
                alpha = max(alpha, value)
                if alpha >= beta:
                    break
            return value
        value = INF
        for r, c in moves:
            board[r][c] = player
            if self._is_win(board, r, c, player):
                score = -WIN_SCORE - depth
            else:
                score = self._minimax(board, depth - 1, alpha, beta, 3 - player, (r, c))
            board[r][c] = EMPTY
            value = min(value, score)
            beta = min(beta, value)
            if alpha >= beta:
                break
        return value

    def _candidates(self, board, limit, preferred=None):
        occupied = [(r, c) for r in range(self.n) for c in range(self.n) if board[r][c] != EMPTY]
        if not occupied:
            return [(self.n // 2, self.n // 2)]
        nearby = set()
        for r, c in occupied:
            for dr in (-2, -1, 0, 1, 2):
                for dc in (-2, -1, 0, 1, 2):
                    rr, cc = r + dr, c + dc
                    if 0 <= rr < self.n and 0 <= cc < self.n and board[rr][cc] == EMPTY:
                        nearby.add((rr, cc))
        mid = (self.n - 1) / 2
        def order(move):
            r, c = move
            local = sum(1 for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                        if (dr or dc) and 0 <= r + dr < self.n and 0 <= c + dc < self.n and board[r + dr][c + dc] != EMPTY)
            tactical = 100000 if self._would_win(board, move, self.player_id) else 0
            tactical += 90000 if self._would_win(board, move, self.opponent) else 0
            return tactical + local * 100 - abs(r - mid) - abs(c - mid)
        result = sorted(nearby, key=order, reverse=True)
        if preferred in result:
            result.remove(preferred)
            result.insert(0, preferred)
        return result[:limit]

    def _would_win(self, board, move, player):
        r, c = move
        board[r][c] = player
        won = self._is_win(board, r, c, player)
        board[r][c] = EMPTY
        return won

    def _is_win(self, board, r, c, player):
        for dr, dc in DIRECTIONS:
            count = 1
            for sign in (-1, 1):
                rr, cc = r + sign * dr, c + sign * dc
                while 0 <= rr < self.n and 0 <= cc < self.n and board[rr][cc] == player:
                    count += 1
                    rr += sign * dr
                    cc += sign * dc
            if count >= self.k:
                return True
        return False

    def _evaluate(self, board):
        """Score all length-K windows; mixed windows are worthless to either side."""
        score = 0
        weights = [0] + [10 ** (i + 1) for i in range(1, self.k + 1)]
        for dr, dc in DIRECTIONS:
            for r in range(self.n):
                for c in range(self.n):
                    end_r, end_c = r + (self.k - 1) * dr, c + (self.k - 1) * dc
                    if not (0 <= end_r < self.n and 0 <= end_c < self.n):
                        continue
                    mine = theirs = 0
                    for i in range(self.k):
                        cell = board[r + i * dr][c + i * dc]
                        mine += cell == self.player_id
                        theirs += cell == self.opponent
                    if not theirs:
                        score += weights[mine]
                    if not mine:
                        score -= weights[theirs] * 1.15
        return int(score)
