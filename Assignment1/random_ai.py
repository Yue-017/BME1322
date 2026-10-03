"""Simple legal-move baseline for local tests."""
import random

NAME = "Random"


class GomokuAI:
    def __init__(self, player_id, board_size, win_length):
        self.board_size = board_size

    def get_move(self, board, last_opponent_move, time_limit):
        return random.choice([(r, c) for r in range(self.board_size)
                              for c in range(self.board_size) if board[r][c] == 0])
