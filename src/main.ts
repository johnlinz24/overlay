import { App } from '@modelcontextprotocol/ext-apps';

// This pane is the bridge between the floating overlay and the Antigravity
// conversation. It must stay open (it can be a background tab).
const statusEl = document.getElementById('status') as HTMLDivElement;
const app = new App({ name: 'Test MCP App', version: '0.3.0' }, {});

interface OverlayMsg {
  id: string;
  text: string;
}

async function relay() {
  try {
    const res = await app.callServerTool({ name: 'app_take_messages', arguments: {} });
    const msgs = ((res.structuredContent as { messages?: OverlayMsg[] })?.messages) ?? [];
    for (const m of msgs) {
      await app.sendMessage({
        role: 'user',
        content: [
          {
            type: 'text',
            text:
              `[Test MCP overlay message ${m.id}] ${m.text}\n\n` +
              `(Answer this, then call the test-mcp tool overlay_reply with ` +
              `message_id="${m.id}" and your full answer as text.)`,
          },
        ],
      });
      statusEl.textContent = `Relayed message ${m.id}`;
    }
  } catch (err) {
    statusEl.textContent = `Relay error: ${String(err)}`;
  }
}

async function init() {
  await app.connect();
  if (!app.getHostCapabilities()?.message) {
    statusEl.textContent =
      'Open Test MCP from a conversation (side pane "+") so the overlay can chat.';
    return;
  }
  statusEl.textContent = 'Overlay bridge active. Keep this tab open.';
  setInterval(relay, 1000);
}

init().catch((err) => {
  statusEl.textContent = `Connect failed: ${String(err)}`;
});
