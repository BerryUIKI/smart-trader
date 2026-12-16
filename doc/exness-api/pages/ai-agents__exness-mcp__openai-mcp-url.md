---
title: "Connect Exness by URL in ChatGPT"
source: "https://www.exness-api.com/ai-agents/exness-mcp/openai-mcp-url"
retrieved: "2026-12-16"
---

# Connect Exness by URL in ChatGPT

Connect ChatGPT directly to the Exness MCP server using its URL, then authorize access to your Exness account. This lets you use available Trading and Partnership tools through a custom MCP connection.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

## Connect directly in ChatGPT

Custom MCP connections depend on your ChatGPT account and workspace permissions. Before you begin, check the requirements in [ChatGPT's custom MCP setup guide](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt).

**1. Add a custom MCP server.** Open **Plugins**, then choose **Add → Add custom MCP server**.

**2. Enter the connection details.** Enter a name, such as `exness_mcp`, and the server URL `https://api.exness.com/mcp`. Use **OAuth** authentication. Review the notice, select **I understand and want to continue**, and select **Create as a plugin**.

![Add the Exness MCP server in ChatGPT with its name, URL, and OAuth authentication](https://www.exness-api.com/img/ai-agents/chatgpt-custom-mcp-form.png)

**3. Connect the server.** In the **Connect exness_mcp** dialog, select **Connect exness_mcp**. The name in the dialog matches the name you entered. If you are not signed in to your Exness Personal Area, sign in as usual when prompted. You will then see the Exness authorization page.

![Connect to the custom Exness MCP server in ChatGPT](https://www.exness-api.com/img/ai-agents/chatgpt-custom-mcp-connect.png)

**4. Authorize account access.** On the Exness authorization page, choose the Trading accounts and Partnership access you need, then authorize the connection.

The illustration below shows the Exness authorization screen. The service name on your screen may differ.

![Illustration of the Exness authorization screen for ChatGPT with Trading and Partnership permission options](https://www.exness-api.com/img/ai-agents/chatgpt-authorization.png)

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
