"""QuizRush - Tkinter GUI client. Network messages are newline-delimited JSON."""
import json
import queue
import socket
import threading
import tkinter as tk

PORT = 5055
BG, PANEL, WHITE, MUTED, DIM = "#101820", "#1B2838", "#F3F6F8", "#A7B4C2", "#34465A"
CONTROL_COLOR, GOOD, BAD = "#31C6B0", "#31C6B0", "#FF7185"
# (accent, card tint) for seats 1-4: red, blue, green, yellow
SEATS = [
    ("#FF5964", "#2A171D"),
    ("#5B8CFF", "#17243A"),
    ("#39D98A", "#172C25"),
    ("#F5C84C", "#30291A"),
]
FONT = "Bahnschrift"


def mix(c1, c2, t):
    """Blend two #rrggbb colours (t=0 -> c1, t=1 -> c2)."""
    a, b = [[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in (c1, c2)]
    return "#%02x%02x%02x" % tuple(round(x * (1 - t) + y * t) for x, y in zip(a, b))


class FlatButton(tk.Label):
    """A label that behaves like a button, so colours look the same on every OS."""

    def __init__(self, parent, text, command, color, fg=BG, size=10, always_click=False):
        super().__init__(parent, text=text, bg=color, fg=fg, font=(FONT, size, "bold"), pady=8)
        self.command, self.color, self.fg, self.enabled = command, color, fg, True
        self.always_click = always_click  # dimmed buttons still react (to explain why)
        self.bind("<Button-1>", lambda e: (self.enabled or self.always_click) and self.command())

    def set_enabled(self, enabled, color=None):
        self.color = color or self.color
        self.enabled = enabled
        if enabled:
            self.config(bg=self.color, fg=self.fg, cursor="hand2")
        else:
            dark_text = self.fg == BG
            self.config(
                bg=mix(self.color, BG, .7),
                cursor="arrow",
                fg=mix(self.color if dark_text else self.fg, BG, .45),
            )

    def paint(self, bg, fg):
        self.enabled = False
        self.config(bg=bg, fg=fg, cursor="arrow")


class QuizRushApp:
    def __init__(self, root, host):
        self.root, self.sock, self.state = root, None, None
        self.my_id, self.connected, self.closing, self.fatal = None, False, False, False
        self.messages = queue.Queue()  # receiver thread -> GUI thread
        self.notice_job = None
        root.title("QuizRush v1.7 - Multiplayer TCP Quiz")
        root.configure(bg=BG)
        root.minsize(800, 620)
        try:
            root.state("zoomed")  # Windows: start maximized
        except tk.TclError:
            try:
                root.attributes("-zoomed", True)  # Linux
            except tk.TclError:  # macOS: fill the screen manually
                root.geometry(
                    f"{min(root.winfo_screenwidth(), 1100)}x"
                    f"{min(root.winfo_screenheight() - 80, 760)}+0+0"
                )
        self.build_header(host)
        self.build_controls()  # bottom parts are packed first so they never get clipped
        self.build_question()
        self.build_board()
        root.protocol("WM_DELETE_WINDOW", self.close_application)
        root.after(100, self.process_messages)
        root.bind("<Configure>", self.resize_question)
        self.render()

    # ------------------------------------------------------------ GUI layout
    def build_header(self, host):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=20, pady=(14, 6))
        tk.Label(top, text="QUIZRUSH", bg=BG, fg=WHITE, font=(FONT, 22, "bold")).pack(side="left")
        tk.Label(
            top,
            text="  REAL-TIME MULTIPLAYER BUZZER QUIZ",
            bg=BG,
            fg=MUTED,
            font=(FONT, 9, "bold"),
        ).pack(side="left", pady=(8, 0))
        self.conn_label = tk.Label(top, bg=BG, font=(FONT, 9, "bold"))
        self.conn_label.pack(side="right")

        row = tk.Frame(self.root, bg=BG)
        row.pack(fill="x", padx=20, pady=(0, 8))
        self.name_entry = self.make_entry(row, "", 16)
        self.host_entry = self.make_entry(row, host, 16)
        self.name_entry.master.pack(side="left", padx=(0, 12))
        self.host_entry.master.pack(side="left", padx=(0, 12))
        self.connect_button = FlatButton(
            row, "CONNECT", self.connect_to_server, CONTROL_COLOR, size=9
        )
        self.connect_button.pack(side="left", padx=(0, 12), pady=(14, 0), ipadx=14)
        self.notice = tk.Label(row, bg=BG, fg=BAD, font=(FONT, 10, "bold"))
        self.notice.pack(side="left", pady=(14, 0))
        self.name_entry.bind("<Return>", lambda e: self.connect_to_server())

    def make_entry(self, parent, text, width):
        box = tk.Frame(parent, bg=BG)
        tk.Label(
            box,
            text="Player name" if not text else "Server address",
            bg=BG,
            fg=MUTED,
            font=(FONT, 8),
        ).pack(anchor="w")
        entry = tk.Entry(
            box,
            width=width,
            bg=PANEL,
            fg=WHITE,
            insertbackground=WHITE,
            relief="flat",
            font=(FONT, 12),
            highlightthickness=1,
            highlightbackground=DIM,
            highlightcolor=GOOD,
            disabledbackground=PANEL,
            disabledforeground=MUTED,
        )
        entry.insert(0, text)
        entry.pack(ipady=5)
        return entry

    def build_board(self):
        board = tk.Frame(self.root, bg=BG)
        board.pack(fill="both", expand=True, padx=20, pady=4)
        for c, w in ((0, 1), (1, 0), (2, 1)):
            board.columnconfigure(c, weight=w, uniform="side" if w else "")
        board.columnconfigure(1, minsize=130)
        board.rowconfigure((0, 1), weight=1, uniform="row", minsize=100)
        self.center_label = tk.Label(
            board,
            text="BUZZ\nFIRST",
            bg=BG,
            fg=CONTROL_COLOR,
            font=(FONT, 17, "bold"),
            justify="center",
        )
        self.center_label.grid(row=0, column=1, rowspan=2)
        self.cards = []
        for seat, (r, c) in enumerate(((0, 0), (0, 2), (1, 0), (1, 2))):
            accent, tint = SEATS[seat]
            frame = tk.Frame(board, bg=tint, highlightthickness=2)
            frame.grid(row=r, column=c, sticky="nsew", padx=6, pady=6)
            name = tk.Label(frame, bg=tint, font=(FONT, 13), pady=0)
            score_caption = tk.Label(
                frame,
                text="SCORE · POINTS",
                bg=tint,
                fg=mix(accent, tint, .6),
                font=(FONT, 7),
            )
            score = tk.Label(frame, bg=tint, fg=accent, font=("Impact", 26))
            status = tk.Label(frame, bg=tint, font=(FONT, 9, "bold"))
            buzz = FlatButton(
                frame,
                "BUZZ IN",
                lambda seat=seat: self.on_buzz(seat),
                accent,
                size=10,
                always_click=True,
            )
            buzz.pack(fill="x", padx=10, pady=(1, 4), side="bottom")
            for w in (name, score_caption, score, status):
                w.pack()
            self.cards.append({
                "frame": frame,
                "name": name,
                "score": score,
                "status": status,
                "buzz": buzz,
            })

    def build_question(self):
        panel = tk.Frame(self.root, bg=PANEL)
        panel.pack(side="bottom", fill="x", padx=26, pady=(4, 6))
        self.q_number = tk.Label(panel, bg=PANEL, fg=MUTED, font=(FONT, 9, "bold"))
        self.q_number.pack(pady=(6, 0))
        self.q_text = tk.Label(
            panel, bg=PANEL, fg=WHITE, font=(FONT, 13, "bold"), wraplength=700
        )
        self.q_text.pack(pady=(2, 5))
        grid = tk.Frame(panel, bg=PANEL)
        grid.pack(fill="x", padx=14, pady=(0, 6))
        grid.columnconfigure((0, 1), weight=1, uniform="ans")
        self.answers = {}
        for i, letter in enumerate("ABCD"):
            button = FlatButton(
                grid,
                letter,
                lambda l=letter: self.send({"type": "ANSWER", "choice": l}),
                DIM,
                fg=WHITE,
                size=10,
            )
            button.grid(row=i // 2, column=i % 2, sticky="ew", padx=5, pady=3)
            self.answers[letter] = button

    def build_controls(self):
        self.message = tk.Label(self.root, bg=BG, fg=WHITE, font=(FONT, 13, "bold"))
        row = tk.Frame(self.root, bg=BG)
        row.pack(side="bottom", pady=(0, 8))
        self.message.pack(side="bottom", pady=(1, 3))
        self.start_button = FlatButton(
            row, "START GAME", self.on_start, CONTROL_COLOR, size=10, always_click=True
        )
        self.next_button = FlatButton(
            row,
            "NEXT QUESTION",
            lambda: self.send({"type": "NEXT"}),
            CONTROL_COLOR,
            size=10,
        )
        for b in (self.start_button, self.next_button):
            b.pack(side="left", padx=8, ipadx=16)

    # ------------------------------------------------------------ networking
    def connect_to_server(self):
        name, host = self.name_entry.get().strip(), self.host_entry.get().strip()
        if not name:
            return self.show_notice("Enter your name first.")
        try:
            #make tcp socket
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(4)
            # perform handshake with server
            self.sock.connect((host, PORT))
            self.sock.settimeout(None)
        except OSError as error:
            self.sock.close()
            self.sock = None
            if isinstance(error, ConnectionRefusedError):
                why = "server not running on that address"
            elif isinstance(error, (socket.timeout, TimeoutError)):
                why = "no reply (firewall, wrong IP or different network)"
            else:
                why = error.strerror or "network error"
            return self.show_notice(f"Cannot reach {host}:{PORT} - {why}.", 8000)
        self.connected, self.fatal, self.my_id = True, False, None
        #start listener
        threading.Thread(
            target=self.receive_from_server, args=(self.sock,), daemon=True
        ).start()
        # first message is JOIN with player name, server will reply with WELCOME and game state
        self.send({"type": "JOIN", "name": name})
        self.render()

    def send(self, message):
        try:
            # send message to server as json with newline delimiter
            self.sock.sendall((json.dumps(message) + "\n").encode("utf-8"))
        except (OSError, AttributeError):
            self.show_notice("Not connected to the server.")

    def receive_from_server(self, sock):
        """Background thread: never touches Tk widgets, only fills the queue."""
        buffer = b""
        try:
            while True:
                data = sock.recv(4096)
                if not data:
                    break
                buffer += data
                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    if line.strip():
                        self.messages.put(json.loads(line.decode("utf-8")))
        except (OSError, ValueError):
            pass
        self.messages.put({"type": "DISCONNECTED"})

    def process_messages(self):
        while not self.messages.empty():
            self.update_game(self.messages.get())
        self.root.after(100, self.process_messages)

    def update_game(self, data):
        kind = data["type"]
        if kind == "WELCOME":
            self.my_id = data["id"]
        elif kind == "STATE":
            self.state = data
        elif kind == "ERROR":
            self.fatal = self.fatal or data.get("fatal", False)
            self.show_notice(data["message"], None if data.get("fatal") else 3000)
        elif kind == "DISCONNECTED":
            self.connected, self.state, self.my_id = False, None, None
            if self.sock:
                self.sock.close()
                self.sock = None
            if not self.fatal and not self.closing:
                self.show_notice("Disconnected from the server.", None)
        self.render()

    def resize_question(self, event):
        if event.widget is self.root:
            self.q_text.config(wraplength=max(320, event.width - 120))

    def show_notice(self, text, ms=3000):
        if self.notice_job:
            self.root.after_cancel(self.notice_job)
        self.notice.config(text=text)
        self.notice_job = (
            self.root.after(ms, lambda: self.notice.config(text="")) if ms else None
        )

    # ------------------------------------------------------------ actions
    def on_buzz(self, seat):
        s = self.state
        p = s["seats"][seat] if s else None
        if not p or p["id"] != self.my_id:
            self.show_notice("That is another player's buzzer. Use the card marked YOU.")
        elif s["phase"] != "question":
            self.show_notice("Wait for the host to start the next question.")
        else:
            self.send({"type": "BUZZ"})  # the server replies with an error if it is locked

    def on_start(self):
        s = self.state
        if not s:
            return self.show_notice("Connect to the server first.")
        if s["host"] != self.my_id:
            return self.show_notice("Only the host can start the game.")
        if s["phase"] == "lobby" and sum(x is not None for x in s["seats"]) < 2:
            return self.show_notice("Need at least 2 players.")
        self.send({"type": "RESTART" if s["phase"] == "finished" else "START"})

    def close_application(self):
        self.closing = True
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
        self.root.destroy()

    # ------------------------------------------------------------ drawing
    def render(self):
        s = self.state
        phase = s["phase"] if s else "lobby"
        my_turn = bool(s) and phase == "question" and s["owner"] == self.my_id
        is_host = bool(s) and s["host"] == self.my_id
        self.conn_label.config(
            text="SERVER CONNECTED" if self.connected else "NOT CONNECTED",
            fg=GOOD if self.connected else BAD,
        )
        for entry in (self.name_entry, self.host_entry):
            entry.config(state="disabled" if self.connected else "normal")
        self.connect_button.set_enabled(not self.connected)

        for seat, card in enumerate(self.cards):
            accent, tint = SEATS[seat]
            p = s["seats"][seat] if s else None
            owner = bool(p) and p["id"] == s["owner"]
            tags = []
            if p and p["id"] == self.my_id:
                tags.append("YOU")
            if p and p["id"] == s["host"]:
                tags.append("HOST")
            status, color = " · ".join(tags), MUTED
            if p and phase == "finished" and p["id"] in s["winners"]:
                status, color = "WINNER!", GOOD
            elif owner:
                status, color = "BUZZED IN!", WHITE
            elif p and p["attempted"] and phase == "question":
                status, color = "LOCKED OUT", BAD
            card["frame"].config(
                highlightbackground=WHITE if owner else mix(accent, BG, .45)
            )
            card["name"].config(
                text=p["name"] if p else f"Player {seat + 1}",
                fg=mix(accent, WHITE, .7) if p else mix(accent, tint, .55),
            )
            card["score"].config(
                text=p["score"] if p else "-",
                fg=accent if p else mix(accent, tint, .6),
            )
            card["status"].config(text=status or " ", fg=color)
            mine = bool(p) and p["id"] == self.my_id
            can_buzz = (
                mine
                and phase == "question"
                and s["owner"] is None
                and not p["attempted"]
            )
            card["buzz"].set_enabled(can_buzz, accent)

        q = s["question"] if s else None
        self.q_number.config(
            text=f"QUESTION {s['number']:02d} / {s['total']:02d}" if q else "QUESTION"
        )
        self.q_text.config(
            text=q["text"] if q else "Join the game and wait for the host to start."
        )
        for letter, button in self.answers.items():
            button.config(text=f"{letter}.  {q['options'][letter]}" if q else letter)
            button.set_enabled(my_turn, DIM)
            if q and phase == "round_over" and s["reveal"] == letter:
                button.paint(GOOD, BG)

        waiting = bool(s) and phase == "lobby" and sum(
            x is not None for x in s["seats"]
        ) < 2
        self.message.config(
            text="Waiting for a 2nd player... "
            if waiting
            else s["message"]
            if s
            else "Enter a name and connect to play."
        )
        last = bool(s) and s["number"] >= s["total"]
        self.start_button.config(
            text="PLAY AGAIN" if phase == "finished" else "START GAME"
        )
        self.start_button.set_enabled(
            is_host
            and (
                phase == "finished"
                or (
                    phase == "lobby"
                    and sum(x is not None for x in s["seats"]) >= 2
                )
            )
        )
        self.next_button.config(text="SHOW WINNER" if last else "NEXT QUESTION")
        self.next_button.set_enabled(is_host and phase == "round_over")


def main():
    root = tk.Tk()
    QuizRushApp(root, "127.0.0.1")
    root.mainloop()


if __name__ == "__main__":
    main()