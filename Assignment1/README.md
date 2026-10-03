# Configurable Gomoku

Run from this folder with Python 3.10+:

```powershell
python main.py --mode ai --board 15 --win 5 --time 2
```

Modes: `human` (two people), `ai` (person versus the built-in AI), and `auto`
(two AIs).  For an external second AI in automatic mode:

```powershell
python main.py --mode auto --opponent .\random_ai.py --board 9 --win 4
```

The submission-compatible AI is `gomoku_ai.py`. Test it with the supplied
referee, for example:

```powershell
python C:\Users\Lenovo\Desktop\assignment-1-code\arena.py .\gomoku_ai.py .\random_ai.py --board 9 --win 4 --games 4 --quiet
```
