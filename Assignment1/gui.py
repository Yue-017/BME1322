"""Tkinter GUI for the configurable Gomoku assignment."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from gomoku_ai import GomokuAI
from gomoku_game import BLACK, EMPTY, WHITE, GameState


class GomokuGUI(tk.Tk):
    SIZE, MARGIN = 660, 34

    def __init__(self):
        super().__init__()
        self.title("广义五子棋 - Alpha-Beta AI")
        self.configure(bg="#f4efe6")
        self.resizable(False, False)
        self.mode = tk.StringVar(value="人机对战")
        self.color = tk.StringVar(value="黑棋（先手）")
        self.n_var, self.k_var = tk.IntVar(value=15), tk.IntVar(value=5)
        self.time_var = tk.DoubleVar(value=1.5)
        self.status = tk.StringVar()
        self.game_over = self.ai_pending = False
        self._build()
        self.new_game()

    def _build(self):
        frame = ttk.Frame(self, padding=14)
        frame.grid()
        settings = ttk.LabelFrame(frame, text="对局设置", padding=10)
        settings.grid(sticky="ew", pady=(0, 10))
        ttk.Label(settings, text="模式").grid(row=0, column=0)
        box = ttk.Combobox(settings, textvariable=self.mode, state="readonly", width=10,
                           values=("双人对战", "人机对战", "机机对战"))
        box.grid(row=0, column=1, padx=(4, 12))
        box.bind("<<ComboboxSelected>>", lambda _e: self._mode_changed())
        ttk.Label(settings, text="玩家执").grid(row=0, column=2)
        self.color_box = ttk.Combobox(settings, textvariable=self.color, state="readonly", width=11,
                                      values=("黑棋（先手）", "白棋（后手）"))
        self.color_box.grid(row=0, column=3, padx=(4, 12))
        ttk.Button(settings, text="新游戏", command=self.new_game).grid(row=0, column=4, columnspan=2, sticky="ew")
        for col, label, var, lo, hi in ((0, "棋盘 N", self.n_var, 5, 15), (2, "连珠 K", self.k_var, 3, 15)):
            ttk.Label(settings, text=label).grid(row=1, column=col, pady=(8, 0))
            ttk.Spinbox(settings, from_=lo, to=hi, textvariable=var, width=7).grid(row=1, column=col + 1, padx=(4, 12), pady=(8, 0))
        ttk.Label(settings, text="AI 时限（秒）").grid(row=1, column=4, pady=(8, 0))
        ttk.Spinbox(settings, from_=0.1, to=5, increment=.1, textvariable=self.time_var, width=7).grid(row=1, column=5, pady=(8, 0))
        self.canvas = tk.Canvas(frame, width=self.SIZE, height=self.SIZE, bg="#ddb46d", highlightthickness=2,
                                highlightbackground="#805b2d")
        self.canvas.grid()
        self.canvas.bind("<Button-1>", self.click)
        ttk.Label(frame, textvariable=self.status, anchor="center", font=("Microsoft YaHei", 11, "bold"), padding=8).grid(sticky="ew")

    def _mode_changed(self):
        self.color_box.configure(state="readonly" if self.mode.get() == "人机对战" else "disabled")

    def new_game(self):
        try:
            self.state = GameState(int(self.n_var.get()), int(self.k_var.get()))
        except (ValueError, tk.TclError):
            messagebox.showerror("设置错误", "请设置 5 ≤ N ≤ 15 且 3 ≤ K ≤ N。")
            return
        self.ais = {BLACK: GomokuAI(BLACK, self.state.size, self.state.win_length),
                    WHITE: GomokuAI(WHITE, self.state.size, self.state.win_length)}
        self.last = {BLACK: None, WHITE: None}
        self.game_over = self.ai_pending = False
        self.draw()
        self.turn_text()
        self.after(100, self.schedule_ai)

    def human_player(self):
        return BLACK if self.color.get().startswith("黑") else WHITE

    def is_ai_turn(self):
        return self.mode.get() == "机机对战" or (self.mode.get() == "人机对战" and self.state.current_player != self.human_player())

    def turn_text(self):
        if self.game_over:
            return
        if self.is_ai_turn():
            self.status.set(f"{'黑棋' if self.state.current_player == BLACK else '白棋'} AI 正在思考…")
        else:
            self.status.set(f"轮到{'黑棋' if self.state.current_player == BLACK else '白棋'}落子")

    def draw(self):
        self.canvas.delete("all")
        n = self.state.size
        self.step = (self.SIZE - 2 * self.MARGIN) / (n - 1)
        end = self.SIZE - self.MARGIN
        for i in range(n):
            p = self.MARGIN + i * self.step
            self.canvas.create_line(self.MARGIN, p, end, p, fill="#6d4c2c")
            self.canvas.create_line(p, self.MARGIN, p, end, fill="#6d4c2c")
            self.canvas.create_text(p, 17, text=i, fill="#4d3823", font=("Arial", 8))
            self.canvas.create_text(17, p, text=i, fill="#4d3823", font=("Arial", 8))
        for r, row in enumerate(self.state.board):
            for c, stone in enumerate(row):
                if stone != EMPTY:
                    self.stone(r, c, stone, (r, c) == self.state.last_move)

    def stone(self, r, c, player, latest):
        x, y = self.MARGIN + c * self.step, self.MARGIN + r * self.step
        radius = max(9, self.step * .38)
        fill = "#202020" if player == BLACK else "#fbf7ea"
        outline = "#111" if player == BLACK else "#9a8e7d"
        self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius, fill=fill, outline=outline, width=2)
        if latest:
            self.canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#e84646", outline="")

    def click(self, event):
        if self.game_over or self.ai_pending or self.is_ai_turn():
            return
        c, r = round((event.x - self.MARGIN) / self.step), round((event.y - self.MARGIN) / self.step)
        if 0 <= r < self.state.size and 0 <= c < self.state.size and self.state.is_legal((r, c)):
            self.play((r, c))
            self.schedule_ai()
        else:
            self.status.set("请选择棋盘内的空位。")

    def schedule_ai(self):
        if not self.game_over and self.is_ai_turn() and not self.ai_pending:
            self.ai_pending = True
            self.after(80, self.ai_move)

    def ai_move(self):
        player = self.state.current_player
        try:
            move = self.ais[player].get_move([row[:] for row in self.state.board], self.last[3 - player], float(self.time_var.get()))
            if not self.state.is_legal(move):
                raise ValueError(f"AI returned illegal move: {move!r}")
            self.play(move)
        except Exception as exc:
            self.game_over = True
            self.status.set(f"AI 错误：{exc}")
            messagebox.showerror("AI 错误", str(exc))
        self.ai_pending = False
        self.schedule_ai()

    def play(self, move):
        player = self.state.current_player
        won = self.state.play(move)
        self.last[player] = move
        self.draw()
        if won or self.state.is_draw:
            self.game_over = True
            text = (f"{'黑棋' if player == BLACK else '白棋'}连成 {self.state.win_length} 子，获胜！" if won else "平局：棋盘已满。")
            self.status.set(text)
            messagebox.showinfo("游戏结束", text)
        else:
            self.turn_text()


def main():
    GomokuGUI().mainloop()


if __name__ == "__main__":
    main()
