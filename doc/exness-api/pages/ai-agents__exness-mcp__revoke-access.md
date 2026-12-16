---
title: "Disconnect Exness MCP"
source: "https://www.exness-api.com/ai-agents/exness-mcp/revoke-access"
retrieved: "2026-12-16"
---

# Disconnect Exness MCP

Revoke OAuth access in your Exness Personal Area to withdraw the permissions you granted to a connected service. To remove the integration from your AI assistant, uninstall the plugin or remove the custom connection in the assistant's settings.

## Revoke OAuth access in Exness

**1. Open Connected services.** Sign in to your Exness Personal Area and go to **Account → API management → Connected services**.

**2. Choose what to revoke.** Select the trash icon next to the service you want to revoke. To revoke access for every service listed on this tab, select **Revoke access to all**.

![Connected services tab showing a trash icon next to a service and the Revoke access to all button](https://www.exness-api.com/img/ai-agents/connected-services-masked.png)

**3. Confirm the revocation.** Review the confirmation dialog and confirm your selection. For a single service, the dialog shows the service name and the **Revoke access** button, as in the example below.

![Exness confirmation dialog showing the permissions to be revoked for Codex](https://www.exness-api.com/img/ai-agents/revoke-confirmation.png)

**4. Check the result.** The revoked service disappears from **Connected services**. If no services remain, you’ll see **No connected services yet**.

![Connected services tab in Exness showing that no services remain](https://www.exness-api.com/img/ai-agents/connected-services-empty.png)

## Remove Exness MCP from your AI assistant

- **Installed plugin.** Open **Plugins**, find **Exness**, and select **Uninstall** or the equivalent option.
- **Custom connection.** Open your assistant’s connector or MCP settings, find the entry you added for `https://api.exness.com/mcp`, and remove it.

To connect again, follow the [setup guide for your assistant](https://www.exness-api.com/ai-agents/exness-mcp/connect).
