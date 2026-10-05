# Configurable Gomoku

Run the graphical version from this folder with Python 3.10+:

```powershell
python main.py
```

The GUI provides 双人对战、人机对战、机机对战. Configure `N`, `K`, and the
AI time limit in the top panel, then click **新游戏**. Black moves first; click
a grid intersection to place a human stone.

The terminal interface is also retained:

```powershell
python main_cli.py --mode auto --board 9 --win 4
```

The submission-compatible AI is `gomoku_ai.py`. Test it with the supplied
referee, for example:

```powershell
python C:\Users\Lenovo\Desktop\assignment-1-code\arena.py .\gomoku_ai.py .\random_ai.py --board 9 --win 4 --games 4 --quiet
```
