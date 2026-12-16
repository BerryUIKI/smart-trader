---
title: "Connect Exness by URL in DeepSeek Harness"
source: "https://www.exness-api.com/ai-agents/exness-mcp/deepseek-mcp-url"
retrieved: "2026-12-16"
---

# Connect Exness by URL in DeepSeek Harness

Use DeepSeek Harness for desktop to connect to Exness MCP from a chat.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

**1. Ask Harness to connect.** Select **New Session** and send the following prompt.

> Connect to the Exness MCP server at [https://api.exness.com/mcp](https://api.exness.com/mcp).

![New DeepSeek Harness session with a prompt to connect to the Exness MCP server](https://www.exness-api.com/img/ai-agents/deepseek-connect-prompt.png)

If Harness asks how to authenticate, use the Exness sign-in flow in your browser. Keep passwords and access tokens out of the chat.

**2. Request the available tools.** Once Harness has set up the connection, ask, **“List the tools available from Exness MCP.”** This can open the Exness authorization flow in your browser.

**3. Authorize account access.** If prompted, sign in to your Exness Personal Area. Review the request, select the Trading accounts and Partnership access you want to grant, then select **Authorise**.

Illustrative Exness authorization screen. The service name on your screen may differ.

![Example Exness authorization screen showing Trading account and Partnership permission options](https://www.exness-api.com/img/ai-agents/deepseek-authorization.png)

**4. Find available tools.** Return to Harness. If the list did not appear after authorization, ask for the available Exness tools again.

The screenshot shows an excerpt from a DeepSeek Harness response. Available tools depend on the permissions you grant.

![Excerpt from a DeepSeek Harness response listing Exness Partnership tools](https://www.exness-api.com/img/ai-agents/deepseek-tool-discovery.png)

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
