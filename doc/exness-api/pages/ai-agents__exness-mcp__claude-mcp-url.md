---
title: "Connect Exness by URL in Claude"
source: "https://www.exness-api.com/ai-agents/exness-mcp/claude-mcp-url"
retrieved: "2026-12-16"
---

# Connect Exness by URL in Claude

Connect Claude directly to the Exness MCP server using a custom connector, then authorize access to your Exness account. Follow the steps below for Claude or use the command-line setup for Claude Code.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

## Connect directly in Claude

**1. Add a custom connector.** Open **Plugins**, then choose **Add → Add custom connector**.

![Add a custom connector in Claude](https://www.exness-api.com/img/ai-agents/claude-custom-connector-menu.png)

**2. Enter the Exness URL.** Name the connector and enter `https://api.exness.com/mcp`. Select **Continue**.

![Enter the Exness MCP URL in Claude](https://www.exness-api.com/img/ai-agents/claude-custom-connector-url.png)

**3. Complete connector setup.** Claude detects **Sign in now** and **Register automatically** for this URL. Review the options and select **Add**.

![OAuth options detected by Claude for the Exness MCP server](https://www.exness-api.com/img/ai-agents/claude-custom-connector-auth.png)

**4. Authorize account access.** If you are not signed in to your Exness Personal Area, sign in as usual when prompted. On the Exness authorization page, choose the Trading accounts and Partnership access you need, then select **Authorise**.

![Exness authorization screen for Claude, showing a masked Trading account and Partnership access options](https://www.exness-api.com/img/ai-agents/claude-authorization-masked.png)

## Connect from Claude Code

If you use Claude Code in a terminal, you can connect to Exness with commands. You need Claude Code installed and available as `claude`.

**1. Add the Exness MCP server.** From your project directory, run:

```bash
claude mcp add --transport http exness https://api.exness.com/mcp
```

**2. Authorize account access.** Start Claude Code in the same directory with `claude`, then enter `/mcp`. Select `exness` and follow the authentication prompt to open the browser flow.

Sign in to your Exness Personal Area if prompted, then choose the Trading accounts and Partnership access you need and authorize the connection. Return to Claude Code when you finish.

**3. Check the configuration.** Use `/mcp` in Claude Code to check the server's status. You can also list your configured servers from the terminal:

```bash
claude mcp list
```

Then ask Claude Code which Exness tools it can use. See the [Claude Code MCP guide](https://code.claude.com/docs/en/mcp) for more configuration options.

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
