"""Configurable (N, K) Gomoku rules and match runner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

EMPTY, BLACK, WHITE = 0, 1, 2
MARKS = {EMPTY: ".", BLACK: "X", WHITE: "O"}
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))


@dataclass
class GameState:
    size: int = 15
    win_length: int = 5

    def __post_init__(self) -> None:
        if self.size < 3 or not 3 <= self.win_length <= self.size:
            raise ValueError("require board size >= 3 and 3 <= win length <= board size")
        self.board = [[EMPTY for _ in range(self.size)] for _ in range(self.size)]
        self.current_player = BLACK
        self.last_move: Optional[tuple[int, int]] = None
        self.winner = EMPTY
        self.moves = 0

    def legal_moves(self) -> list[tuple[int, int]]:
        return [(r, c) for r in range(self.size) for c in range(self.size)
                if self.board[r][c] == EMPTY]

    def is_legal(self, move: tuple[int, int]) -> bool:
        r, c = move
        return 0 <= r < self.size and 0 <= c < self.size and self.board[r][c] == EMPTY

    def play(self, move: tuple[int, int]) -> bool:
        """Place the current player's stone. Return whether it wins the game."""
        if self.winner or not self.is_legal(move):
            raise ValueError("illegal move or game is already over")
        r, c = move
        player = self.current_player
        self.board[r][c] = player
        self.last_move = move
        self.moves += 1
        won = self.is_winning_move(r, c, player)
        if won:
            self.winner = player
        elif self.moves < self.size * self.size:
            self.current_player = WHITE if player == BLACK else BLACK
        return won

    def is_winning_move(self, r: int, c: int, player: int) -> bool:
        for dr, dc in DIRECTIONS:
            total = 1
            for sign in (-1, 1):
                rr, cc = r + sign * dr, c + sign * dc
                while 0 <= rr < self.size and 0 <= cc < self.size and self.board[rr][cc] == player:
                    total += 1
                    rr += sign * dr
                    cc += sign * dc
            if total >= self.win_length:
                return True
        return False

    @property
    def is_draw(self) -> bool:
        return not self.winner and self.moves == self.size * self.size

    def display(self) -> str:
        header = "    " + " ".join(f"{c:>2}" for c in range(self.size))
        rows = [header]
        for r, row in enumerate(self.board):
            rows.append(f"{r:>3} " + " ".join(f"{MARKS[x]:>2}" for x in row))
        return "\n".join(rows)


def run_ai_game(
    state: GameState,
    black_ai,
    white_ai,
    time_limit: float = 2.0,
    show: bool = True,
) -> int:
    """Run an AI-vs-AI game. Raises ValueError if an AI returns an illegal move."""
    ais = {BLACK: black_ai, WHITE: white_ai}
    last_by_player = {BLACK: None, WHITE: None}
    while not state.winner and not state.is_draw:
        player = state.current_player
        move = ais[player].get_move([row[:] for row in state.board], last_by_player[WHITE if player == BLACK else BLACK], time_limit)
        if not isinstance(move, tuple) or len(move) != 2 or not state.is_legal(move):
            raise ValueError(f"AI {player} returned illegal move: {move!r}")
        state.play(move)
        last_by_player[player] = move
        if show:
            print(f"{MARKS[player]} -> {move}")
            print(state.display())
    return state.winner
