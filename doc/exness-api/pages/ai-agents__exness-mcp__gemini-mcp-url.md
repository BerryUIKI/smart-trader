---
title: "Connect Exness by URL in Gemini"
source: "https://www.exness-api.com/ai-agents/exness-mcp/gemini-mcp-url"
retrieved: "2026-12-16"
---

# Connect Exness by URL in Gemini

Add Exness MCP as a custom connector to use available Exness tools in your Gemini conversations.

Before connecting, review the [capabilities and permissions](https://www.exness-api.com/ai-agents/overview#capabilities-and-permissions) to choose the access you need.

**1. Open Connectors.** In Gemini, select **Customise** in the sidebar, open the **Connectors** tab, then select **+ Custom**.

![Gemini Connectors tab with the Custom button](https://www.exness-api.com/img/ai-agents/gemini-connectors.png)

**2. Enter the Exness server URL.** In **MCP server URL**, enter `https://api.exness.com/mcp` and select **Next**.

![Gemini MCP server setup with the Exness URL entered](https://www.exness-api.com/img/ai-agents/gemini-server-url.png)

**3. Confirm the connection in Gemini.** Review the details in **Connect this MCP server**. If you accept the security and privacy risks, select the checkbox and then select **Connect**.

![Gemini connection confirmation with the Google account masked and the checkbox selected](https://www.exness-api.com/img/ai-agents/gemini-connect-confirmation-masked.png)

**4. Link your Google Account.** In the Google Account linking window, review the requested access, scroll to the bottom, and confirm that you agree to link the accounts.

![Google Account linking window for the custom Exness app](https://www.exness-api.com/img/ai-agents/gemini-link-account.png)

**5. Authorize account access in Exness.** Sign in to your Exness Personal Area if prompted. Review the request from Google, choose the Trading accounts and Partnership permissions you want to grant, and select **Authorise**.

![Exness authorization screen for Google with Trading and Partnership permission options](https://www.exness-api.com/img/ai-agents/gemini-authorization.png)

**6. Save the custom app.** Return to Gemini. In **Save your custom app**, keep **Exness** as the name and select **Connect**. Gemini shows the actions it detects during setup. Exness enforces the permissions you granted when Gemini uses those actions.

![Gemini Save your custom app dialog with the Exness name and Connect button](https://www.exness-api.com/img/ai-agents/gemini-save-app.png)

**7. Find available tools.** Start a chat and ask, **“Use Exness MCP to list the tools available in this chat.”** The screenshot shows an excerpt from a Gemini response. The available tools depend on the permissions you grant.

![Excerpt from a Gemini response listing Exness Trading tools](https://www.exness-api.com/img/ai-agents/gemini-tool-discovery.png)

## Verify your connection

Follow the [connection verification steps](https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting#use-the-tools) to run a read-only Exness tool and check the result.
