---
title: "Connect Exness to other AI assistants"
source: "https://www.exness-api.com/ai-agents/exness-mcp/other-mcp-clients"
retrieved: "2026-12-16"
---

# Connect Exness to other AI assistants

Connect your AI assistant or platform directly to the Exness MCP server to use available Trading and Partnership tools. Your assistant must support remote HTTP MCP connections and OAuth authorization.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

## Connect by URL

If your AI assistant or platform supports remote HTTP MCP servers, connect to Exness using this URL:

```text
https://api.exness.com/mcp
```

**1. Add the server.** Follow your assistant's or platform's instructions for adding a remote HTTP MCP server and enter the URL above.

**2. Authorize account access.** When Exness opens the OAuth page, choose the Trading accounts and Partnership access you need, then authorize the connection. Available tools depend on your assistant and the access you approve.

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
