"""Floating chatbot overlay, hidden from the taskbar and Alt+Tab."""
import ctypes
import json
import os
import socket
import sys
import threading
import time
import tkinter as tk
import urllib.request

# Single instance
_lock = socket.socket()
try:
    _lock.bind(("127.0.0.1", 8766))
except OSError:
    sys.exit(0)

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000

BG, PANEL, FG, MUTED, ACCENT = "#27272a", "#18181b", "#f4f4f5", "#a1a1aa", "#3b82f6"

BASE = "http://127.0.0.1:8765"


def _http(path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read().decode())

root = tk.Tk()
root.title("Test MCP Chat")
root.configure(bg=BG)
root.attributes("-topmost", True)
root.geometry("380x520+80+80")
root.minsize(320, 360)
# Native "tool window": small title bar, hidden from the taskbar/Alt+Tab,
# and (unlike a borderless window) it can receive keyboard input.
root.attributes("-toolwindow", True)

# --- input row (packed at the bottom FIRST so it is never squeezed out)
inp = tk.Frame(root, bg=BG)
inp.pack(side="bottom", fill="x", padx=8, pady=8)
send_btn = tk.Button(inp, text="Send", bg=ACCENT, fg="white", bd=0, padx=14,
                     activebackground="#2563eb", activeforeground="white")
send_btn.pack(side="right", ipady=4)
entry = tk.Entry(inp, bg=PANEL, fg=FG, insertbackground=FG, bd=0, font=("Segoe UI", 10))
entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 6))

tk.Label(root, text="Uses the model selected in your Antigravity chat", bg=BG, fg=MUTED,
         font=("Segoe UI", 8)).pack(side="top", anchor="w", padx=8, pady=4)

# --- transcript (fills what is left)
frame = tk.Frame(root, bg=BG)
frame.pack(side="top", fill="both", expand=True, padx=8)
log = tk.Text(frame, bg=PANEL, fg=FG, bd=0, wrap="word", state="disabled",
              font=("Segoe UI", 10), padx=8, pady=6, highlightthickness=0)
scroll = tk.Scrollbar(frame, command=log.yview)
log.configure(yscrollcommand=scroll.set)
scroll.pack(side="right", fill="y")
log.pack(side="left", fill="both", expand=True)
log.tag_configure("user", foreground=ACCENT, spacing1=6)
log.tag_configure("bot", foreground=FG, spacing1=6)
log.tag_configure("err", foreground="#f87171", spacing1=6)
log.tag_configure("meta", foreground=MUTED, font=("Segoe UI", 8))

history = []


def append(text: str, tag: str) -> None:
    log.configure(state="normal")
    log.insert("end", text + "\n", tag)
    log.configure(state="disabled")
    log.see("end")


_reply_cursor = [0]
_pending: set[str] = set()


def send(_event=None) -> None:
    text = entry.get().strip()
    if not text:
        return
    entry.delete(0, "end")
    append(f"You: {text}", "user")
    try:
        mid = _http("/api/chat", {"text": text})["id"]
        _pending.add(mid)
        append("Sent to Antigravity, waiting for reply…", "meta")
    except Exception as exc:  # noqa: BLE001
        append(f"Error: {exc}", "err")


def poll_replies() -> None:
    def work() -> None:
        try:
            d = _http(f"/api/chat/replies?since={_reply_cursor[0]}")
            root.after(0, lambda: show(d))
        except Exception:  # noqa: BLE001
            pass

    def show(d: dict) -> None:
        _reply_cursor[0] = d.get("next", _reply_cursor[0])
        for r in d.get("replies", []):
            _pending.discard(r["id"])
            append(f"AI: {r['text']}", "bot")

    threading.Thread(target=work, daemon=True).start()
    root.after(1000, poll_replies)

send_btn.configure(command=send)
entry.bind("<Return>", send)
root.bind("<Escape>", lambda e: root.destroy())
entry.bind("<Button-1>", lambda e: entry.focus_set(), add="+")
append("Chat ready. Keep the Test MCP tab open in Antigravity, then type below.", "meta")
poll_replies()


def dark_title_bar() -> None:
    try:
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        val = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), 4)
    except Exception:  # noqa: BLE001
        pass


root.update_idletasks()
dark_title_bar()
root.after(50, lambda: (root.lift(), root.focus_force(), entry.focus_set()))
root.mainloop()
