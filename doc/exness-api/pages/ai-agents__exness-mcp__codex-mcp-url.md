---
title: "Connect Exness by URL in Codex"
source: "https://www.exness-api.com/ai-agents/exness-mcp/codex-mcp-url"
retrieved: "2026-12-16"
---

# Connect Exness by URL in Codex

Connect Codex directly to the Exness MCP server using its URL, then authorize access to your Exness account. Follow the desktop steps below or use the command-line setup for Codex CLI.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

## Connect in Codex Desktop

These screenshots show Codex Desktop.

**1. Add a custom MCP server.** Go to **Plugins → MCPs → Add → Add MCP server**.

![Add an MCP server in Codex](https://www.exness-api.com/img/ai-agents/codex-add-mcp-menu.png)

**2. Enter the URL.** Choose **Streamable HTTP**, enter `https://api.exness.com/mcp`, and select **Save**.

![Enter the Exness MCP URL in Codex](https://www.exness-api.com/img/ai-agents/codex-custom-mcp-form.png)

**3. Authorize account access.** If you are not signed in to your Exness Personal Area, sign in as usual when prompted. On the Exness authorization page, choose the Trading accounts and Partnership access you need, then authorize the connection.

![Example Exness authorization screen in Codex, showing Trading accounts and Partnership access](https://www.exness-api.com/img/ai-agents/codex-authorization.png)

## Connect from Codex CLI

If you use Codex in a terminal, you can set up the connection with commands instead of the desktop interface. You need Codex CLI installed and available as `codex`.

**1. Add the Exness MCP server.** Run this command in your terminal:

```bash
codex mcp add exness --url https://api.exness.com/mcp
```

**2. Authorize account access.** If the add command opens a browser authorization flow, complete it. Otherwise, start it with:

```bash
codex mcp login exness
```

Sign in to your Exness Personal Area if prompted, then choose the Trading accounts and Partnership access you need and authorize the connection.

**3. Check the configuration.** Confirm that `exness` appears in your configured MCP servers:

```bash
codex mcp list
```

Then open Codex CLI and ask which Exness tools it can use. See the [Codex MCP setup guide](https://developers.openai.com/codex/mcp) for more configuration options.

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
