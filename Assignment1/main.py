"""Command-line Gomoku: human-human, human-AI, or AI-AI."""

from __future__ import annotations

import argparse
import importlib.util
import time
from pathlib import Path

from gomoku_ai import GomokuAI
from gomoku_game import BLACK, EMPTY, MARKS, WHITE, GameState


def load_ai(path: str):
    spec = importlib.util.spec_from_file_location("external_gomoku_ai", Path(path))
    if spec is None or spec.loader is None:
        raise ValueError(f"cannot load AI from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.GomokuAI, getattr(module, "NAME", Path(path).stem)


def human_move(state: GameState):
    while True:
        raw = input(f"{MARKS[state.current_player]} move (row col, or q): ").strip().lower()
        if raw in {"q", "quit", "exit"}:
            raise KeyboardInterrupt
        try:
            r, c = map(int, raw.replace(",", " ").split())
            if state.is_legal((r, c)):
                return r, c
        except ValueError:
            pass
        print("Invalid move. Enter two empty, in-range coordinates, e.g. 7 7.")


def ai_move(ai, state, last_opponent_move, time_limit):
    started = time.perf_counter()
    move = ai.get_move([row[:] for row in state.board], last_opponent_move, time_limit)
    elapsed = time.perf_counter() - started
    if not state.is_legal(move):
        raise ValueError(f"AI returned illegal move: {move!r}")
    print(f"AI {MARKS[state.current_player]} -> {move} ({elapsed:.3f}s)")
    return move


def main():
    parser = argparse.ArgumentParser(description="Configurable Gomoku")
    parser.add_argument("--mode", choices=("human", "ai", "auto"), default="ai",
                        help="human=human-human, ai=human-AI, auto=AI-AI")
    parser.add_argument("--board", type=int, default=15)
    parser.add_argument("--win", type=int, default=5)
    parser.add_argument("--time", type=float, default=2.0, help="AI time budget in seconds")
    parser.add_argument("--human-color", choices=("black", "white"), default="black")
    parser.add_argument("--opponent", help="AI .py file for white in auto mode")
    args = parser.parse_args()
    state = GameState(args.board, args.win)
    human_player = BLACK if args.human_color == "black" else WHITE
    own = GomokuAI(BLACK, args.board, args.win)
    other_cls = GomokuAI
    if args.opponent:
        other_cls, _ = load_ai(args.opponent)
    ais = {BLACK: own, WHITE: other_cls(WHITE, args.board, args.win)}
    last_by_player = {BLACK: None, WHITE: None}

    print(state.display())
    try:
        while not state.winner and not state.is_draw:
            player = state.current_player
            if args.mode == "human" or (args.mode == "ai" and player == human_player):
                move = human_move(state)
            else:
                move = ai_move(ais[player], state, last_by_player[3 - player], args.time)
            state.play(move)
            last_by_player[player] = move
            print(state.display())
    except KeyboardInterrupt:
        print("\nGame stopped.")
        return
    print("Draw." if state.is_draw else f"{MARKS[state.winner]} wins!")


if __name__ == "__main__":
    main()
