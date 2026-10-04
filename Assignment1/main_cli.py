"""Command-line entry point for users who prefer a terminal."""

from __future__ import annotations

import argparse
import time

from gomoku_ai import GomokuAI
from gomoku_game import BLACK, MARKS, WHITE, GameState


def main():
    parser = argparse.ArgumentParser(description="Configurable Gomoku CLI")
    parser.add_argument("--mode", choices=("human", "ai", "auto"), default="ai")
    parser.add_argument("--board", type=int, default=15)
    parser.add_argument("--win", type=int, default=5)
    parser.add_argument("--time", type=float, default=2.0)
    parser.add_argument("--human-color", choices=("black", "white"), default="black")
    args = parser.parse_args()
    state = GameState(args.board, args.win)
    human = BLACK if args.human_color == "black" else WHITE
    ais = {BLACK: GomokuAI(BLACK, args.board, args.win), WHITE: GomokuAI(WHITE, args.board, args.win)}
    last = {BLACK: None, WHITE: None}
    print(state.display())
    while not state.winner and not state.is_draw:
        player = state.current_player
        if args.mode == "human" or (args.mode == "ai" and player == human):
            try:
                move = tuple(map(int, input("row col: ").replace(",", " ").split()))
            except ValueError:
                print("Please enter: row col")
                continue
        else:
            began = time.perf_counter()
            move = ais[player].get_move([row[:] for row in state.board], last[3 - player], args.time)
            print(f"AI {MARKS[player]} -> {move} ({time.perf_counter() - began:.3f}s)")
        if len(move) != 2 or not state.is_legal(move):
            print("Illegal move.")
            continue
        state.play(move)
        last[player] = move
        print(state.display())
    print("Draw." if state.is_draw else f"{MARKS[state.winner]} wins!")


if __name__ == "__main__":
    main()
