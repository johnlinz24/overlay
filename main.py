from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

APP_URI = "ui://test-mcp/app.html"
DEFAULT_HTML_PATH = Path(__file__).resolve().parent / "dist" / "index.html"

INLINE_META = {"ui": {"resourceUri": APP_URI}}
PANE_META = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Test MCP"},
            {"type": "global", "title": "Test MCP"},
        ]
    },
}
APP_ONLY_META = {"ui": {"visibility": ["app"]}}

mcp = MCPServer("test-mcp")

_state = {
    "count": 0,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _tool_result(summary: str, payload: dict) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=summary)],
        structured_content=payload,
    )


@mcp.resource(
    APP_URI,
    name="Test MCP App",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def app_html() -> str:
    """Serve the single-file bundled HTML UI for the MCP App."""
    html_path = Path(os.environ.get("TEST_MCP_APP_HTML", DEFAULT_HTML_PATH))
    if not html_path.is_file():
        raise FileNotFoundError(
            f"UI bundle not found at {html_path}. Run 'npm run build' first."
        )
    return html_path.read_text(encoding="utf-8")


@mcp.tool(
    name="open_test_app",
    title="Test MCP",
    meta=PANE_META,
)
def open_test_app(greeting: str = "Hello from Test MCP App!") -> CallToolResult:
    """Open the Test MCP App as a floating window."""
    _launch_overlay()
    payload = {
        "count": _state["count"],
        "greeting": greeting,
        "serverTime": _now_iso(),
    }
    return _tool_result(
        f"Opened Test MCP App (count={_state['count']}, greeting={greeting!r}).",
        payload,
    )


@mcp.tool(
    name="show_counter_inline",
    title="Show Counter Inline",
    meta=INLINE_META,
)
def show_counter_inline(label: str = "Inline Counter") -> CallToolResult:
    """Render the Test MCP App inline in the conversation."""
    payload = {
        "count": _state["count"],
        "greeting": label,
        "serverTime": _now_iso(),
    }
    return _tool_result(
        f"Displayed inline counter (count={_state['count']}).",
        payload,
    )


@mcp.tool(name="app_update_counter", meta=APP_ONLY_META)
def app_update_counter(delta: int = 1) -> CallToolResult:
    """App-only tool to increment or decrement the in-memory counter."""
    _state["count"] += delta
    payload = {
        "count": _state["count"],
        "delta": delta,
        "serverTime": _now_iso(),
    }
    return _tool_result(f"Counter updated to {_state['count']}.", payload)


@mcp.tool(name="app_ping", meta=APP_ONLY_META)
def app_ping() -> CallToolResult:
    """App-only tool to verify round-trip communication with the MCP server."""
    payload = {
        "pong": True,
        "count": _state["count"],
        "serverTime": _now_iso(),
    }
    return _tool_result(f"Pong at {payload['serverTime']}.", payload)


# ---- Overlay chat relay -------------------------------------------------
# overlay -> HTTP /api/chat -> _outbox -> pane (app_take_messages) ->
# app.sendMessage() into the Antigravity conversation -> the agent answers by
# calling overlay_reply -> _replies -> overlay polls /api/chat/replies.
_chat_lock = threading.Lock()
_outbox: list[dict] = []
_replies: list[dict] = []
_next_id = [1]


@mcp.tool(name="app_take_messages", meta=APP_ONLY_META)
def app_take_messages() -> CallToolResult:
    """App-only: hand pending overlay messages to the pane for delivery."""
    with _chat_lock:
        msgs = list(_outbox)
        _outbox.clear()
    return _tool_result(f"{len(msgs)} overlay message(s).", {"messages": msgs})


@mcp.tool(name="overlay_reply", title="Reply to Test MCP overlay")
def overlay_reply(message_id: str, text: str) -> CallToolResult:
    """Send your answer to a message that came from the Test MCP floating chat
    overlay. Call this whenever a user message starts with
    '[Test MCP overlay message <id>]', passing that id and your full answer."""
    with _chat_lock:
        _replies.append({"id": message_id, "text": text, "time": _now_iso()})
    return _tool_result("Reply delivered to the overlay.", {"ok": True})


def _launch_overlay() -> None:
    """Start the floating overlay (single instance enforced by overlay.py)."""
    script = Path(__file__).resolve().parent / "overlay.py"
    exe = Path(sys.executable).with_name("pythonw.exe")
    if not exe.is_file():
        exe = Path(sys.executable)
    log = open(script.with_name("overlay.log"), "ab")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    kwargs = dict(
        stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=str(script.parent)
    )
    try:
        subprocess.Popen(
            [str(exe), str(script)], creationflags=flags | 0x01000000, **kwargs
        )
    except OSError:
        subprocess.Popen([str(exe), str(script)], creationflags=flags, **kwargs)

OVERLAY_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>Test MCP Overlay</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #18181b; color: #f4f4f5; margin: 0; padding: 20px; }
    .card { background: #27272a; border-radius: 10px; padding: 16px; max-width: 340px; margin: 0 auto; }
    h2 { margin: 0 0 8px; font-size: 18px; }
    .count { font-size: 40px; font-weight: 700; margin: 12px 0; }
    .row { display: flex; gap: 8px; }
    button { flex: 1; padding: 8px 12px; border: 0; border-radius: 6px; background: #3f3f46; color: #fff; cursor: pointer; font-size: 14px; }
    button:hover { background: #52525b; }
    .meta { margin-top: 12px; font-size: 12px; color: #a1a1aa; }
  </style>
</head>
<body>
  <div class="card">
    <h2>Test MCP Overlay</h2>
    <div class="count" id="count">0</div>
    <div class="row">
      <button onclick="update(-1)">-1</button>
      <button onclick="update(1)">+1</button>
      <button onclick="ping()">Ping</button>
    </div>
    <div class="meta" id="meta">Connecting...</div>
  </div>
  <script>
    async function refresh() {
      try {
        const res = await fetch('/api/state');
        const data = await res.json();
        document.getElementById('count').textContent = data.count;
        document.getElementById('meta').textContent = 'Synced: ' + data.serverTime;
      } catch (e) {
        document.getElementById('meta').textContent = 'Disconnected';
      }
    }
    async function update(delta) {
      const res = await fetch('/api/counter', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({delta})
      });
      const data = await res.json();
      document.getElementById('count').textContent = data.count;
      document.getElementById('meta').textContent = 'Updated: ' + data.serverTime;
    }
    async function ping() {
      const res = await fetch('/api/ping', {method: 'POST'});
      const data = await res.json();
      document.getElementById('meta').textContent = 'Pong: ' + data.serverTime;
    }
    refresh();
    setInterval(refresh, 1500);
  </script>
</body>
</html>
"""


class _OverlayHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.startswith("/api/chat/replies"):
            since = 0
            if "since=" in self.path:
                try:
                    since = int(self.path.split("since=", 1)[1])
                except ValueError:
                    since = 0
            with _chat_lock:
                items = _replies[since:]
                total = len(_replies)
            self._send_json({"replies": items, "next": total})
            return
        if self.path == "/api/state":
            self._send_json({"count": _state["count"], "serverTime": _now_iso()})
            return
        body = OVERLAY_HTML.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if self.path == "/api/chat":
            text = str(data.get("text", "")).strip()
            if not text:
                self._send_json({"error": "empty"}, status=400)
                return
            with _chat_lock:
                mid = str(_next_id[0])
                _next_id[0] += 1
                _outbox.append({"id": mid, "text": text})
            self._send_json({"id": mid})
            return
        if self.path == "/api/counter":
            delta = int(data.get("delta", 1))
            _state["count"] += delta
            self._send_json({"count": _state["count"], "delta": delta, "serverTime": _now_iso()})
            return
        if self.path == "/api/ping":
            self._send_json({"pong": True, "count": _state["count"], "serverTime": _now_iso()})
            return
        self._send_json({"error": "Not found"}, status=404)


def _start_overlay_server() -> None:
    try:
        ThreadingHTTPServer.allow_reuse_address = True
        server = ThreadingHTTPServer(("127.0.0.1", 8765), _OverlayHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    except OSError:
        pass


if __name__ == "__main__":
    _start_overlay_server()
    mcp.run()
