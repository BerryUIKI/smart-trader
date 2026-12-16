---
title: "Connect Exness by URL in Grok"
source: "https://www.exness-api.com/ai-agents/exness-mcp/grok-mcp-url"
retrieved: "2026-12-16"
---

# Connect Exness by URL in Grok

Add Exness MCP as a custom connector to use available Exness tools in your Grok conversations.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

**1. Open Connect Apps.** In Grok, select the apps icon next to your profile in the lower-left corner.

**2. Add a custom connector.** Scroll to the bottom of **Connect Apps** and select **Add a custom connector**.

![Add a custom connector button at the bottom of Connect Apps in Grok](https://www.exness-api.com/img/ai-agents/grok-connect-apps.png)

**3. Enter the connection details.** Enter a name, such as `exness_mcp`, and set **Server URL** to `https://api.exness.com/mcp`. Leave **Headers** blank and select **Add MCP**.

![Grok Add MCP Server form with the Exness server URL](https://www.exness-api.com/img/ai-agents/grok-add-mcp.png)

**4. Authorize account access.** In the Exness window, sign in to your Personal Area if prompted. Review the requesting service and the permissions. Select the Trading accounts and Partnership access you need, then select **Authorise** if you trust the request.

![Exness authorization screen for Grok with a masked Trading account and Partnership access options](https://www.exness-api.com/img/ai-agents/grok-authorization-masked.png)

**5. Find available tools.** Return to Grok and ask, **“Use Exness to show which Exness tools are available in this chat.”**

The screenshot shows an excerpt from a Grok response.

![Excerpt from a Grok response listing Exness Trading tools](https://www.exness-api.com/img/ai-agents/grok-tool-discovery.png)

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
