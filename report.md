# Assignment 1: Configurable Gomoku

## Design

`main.py` supplies human-human, human-AI, and AI-AI command-line modes.
`gomoku_game.py` owns the configurable `(N, K)` rules, legal moves, draw
checks, and four-direction win detection. `gomoku_ai.py` is independent of the
UI and implements the required referee protocol.

## AI

The AI uses iterative deepening minimax with alpha-beta pruning. It generates
candidates within two cells of existing stones, orders tactical winning and
blocking moves first, and limits the candidate set so it can return promptly.
Its evaluation scans every length-`K` window in all four directions: a window
containing both colours is neutral, while unblocked windows receive an
exponentially increasing score based on their stone count. All sizes and
weights derive from constructor parameters, not fixed 15x15 or five-in-a-row
assumptions.

## Experiments

Run the referee commands in `README.md` for at least 20 games per configuration
and record the resulting win rate, average move time, and game length here.
Use at least two configurations such as `(15,5)` and `(9,4)` before submission.
