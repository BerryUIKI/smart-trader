---
title: "Troubleshooting Exness MCP"
source: "https://www.exness-api.com/ai-agents/exness-mcp/troubleshooting"
retrieved: "2026-12-16"
---

# Troubleshooting Exness MCP

## Start with three checks

1

Check the setup

If you installed a plugin, confirm its publisher is Exness. If you connected by URL, use https://api.exness.com/mcp.

2

Check authorization

Sign in to your Exness Personal Area if prompted. Select your accounts and access, choose Authorise, then return to your AI assistant.

3

Check access

Check the Trading accounts selected during authorization. For Partnership, Read-only does not allow tools that change data; choose Full access to use those tools.

## Find and connect Exness

| What you see | What to do |
| --- | --- |
| Exness does not appear in search | Open the [ChatGPT listing](https://chatgpt.com/plugins/plugin_asdk_app_6acef2eb4fec8191b534c9b7dedebe02?open_in_app) or [Claude listing](https://claude.ai/directory/exness-mcp) directly. Check that your account or workspace allows the plugin. |
| Claude shows **Sign in to add** | Sign in to Claude, then return to the Exness listing. |
| Codex does not show Exness under **Sources → Use plugins** | Check that Exness is installed in the account you use for Codex. In a managed workspace, ask your administrator whether the plugin is available to you. |
| The option to add a custom MCP server or connector is missing | Check your assistant's account and workspace requirements. In a managed workspace, ask your administrator whether custom MCP connections are allowed. See the setup guide for [ChatGPT](https://www.exness-api.com/ai-agents/exness-mcp/openai-mcp-url), [Codex](https://www.exness-api.com/ai-agents/exness-mcp/codex-mcp-url), or [Claude](https://www.exness-api.com/ai-agents/exness-mcp/claude-mcp-url). |
| A direct MCP connection does not connect | Check that the URL is `https://api.exness.com/mcp`. In Codex, select **Streamable HTTP**. Save the connection and complete any Exness authorization step. |
| You opened the MCP URL in a browser or pasted it into a chat | Follow the [connection guide](https://www.exness-api.com/ai-agents/exness-mcp/connect) for your assistant. For [DeepSeek Harness](https://www.exness-api.com/ai-agents/exness-mcp/deepseek-mcp-url), ask Harness to set up the connection, then complete Exness authorization when prompted. |
| Your AI assistant or platform cannot complete OAuth authorization | Check that it supports remote HTTP MCP servers and OAuth authorization. See [Other AI assistants](https://www.exness-api.com/ai-agents/exness-mcp/other-mcp-clients) and your platform's MCP setup instructions. |
| Claude stops at **Finish connecting a connector?** | If you started the connection in Claude, select **Continue connecting** to proceed to Exness. |
| Exness shows a sign-in page instead of account and access options | Sign in to your Exness Personal Area as usual. You will then see the authorization page. Signing in to ChatGPT or Claude does not replace Exness sign-in. |
| Exness asks you to authorize access | Select the Trading accounts you want to use and the Partnership access needed for your tasks, then select **Authorise**. Installing the plugin alone does not grant access to your account data. |
| You closed or declined the authorization flow | Return to your assistant and start the connection or authorization again. Complete Exness sign-in and the account and access selection, then return to your assistant. |
| Exness worked before, but now asks you to authenticate or reconnect | Your authorization may have expired or been revoked. Open the Exness connection settings and select **Authenticate** for a custom MCP server or **Reconnect** for a plugin, where shown. Sign in to your Exness Personal Area if prompted, then select the Trading accounts and Partnership access you need and authorize the connection again. |

## Connect from the command line

| What you see | What to do |
| --- | --- |
| The terminal reports `codex: command not found` or `claude: command not found` | Install the relevant CLI using its official setup instructions. If you just installed it, close and reopen Terminal or PowerShell, then try again. If the command is still not found, check the CLI's setup instructions for making it available in your terminal. Alternatively, use the desktop setup in the [Codex](https://www.exness-api.com/ai-agents/exness-mcp/codex-mcp-url) or [Claude](https://www.exness-api.com/ai-agents/exness-mcp/claude-mcp-url) guide. |
| Exness is listed, but authentication is still required | In Codex, run `codex mcp login exness`. In an interactive Claude Code session, enter `/mcp`, select `exness`, and follow the authentication prompt. Complete Exness sign-in and authorization in your browser. A server appearing in the list only confirms that it is configured. |
| Claude Code does not show the server you added | Start Claude Code in the same project directory where you ran `claude mcp add`. See the [Claude Code setup steps](https://www.exness-api.com/ai-agents/exness-mcp/claude-mcp-url#connect-from-claude-code). |
| The authorization browser window does not open in Claude Code | If Claude Code provides an authorization URL, open it manually in your browser and follow the terminal prompts. See the [Claude Code MCP guide](https://code.claude.com/docs/en/mcp#authenticate-with-remote-mcp-servers). |

## Use the tools

Ask your assistant to use an Exness tool for the access you want to verify. For example:

- **Trading.** “Use Exness to show the account overview for trading account [account number].” Replace `[account number]` with a Trading account number you selected during authorization.
- **Partnership.** “Use Exness to show my partnership overview.”
- **Documentation.** “Use Exness to find the API guide on request signing.”

Check that the assistant calls an Exness tool and returns the requested result. A documentation lookup only verifies access to public documentation. To verify account access, run a Trading or Partnership check.

| What you see | What to do |
| --- | --- |
| The assistant does not use Exness | Ask it to use Exness for the task. In Codex, select Exness under **Sources → Use plugins** when available. |
| A Trading or Partnership tool is missing | Check that the Exness connection is enabled and that you completed authorization with the accounts and access needed for your task. Ask which Exness tools are available. In a managed workspace, check whether your administrator restricts tools. If the tool is still unavailable, check whether your connection provides it. |
| The connection looks active, but account data is unavailable | Ask your assistant to use an Exness tool that reads account data and report the result. A documentation answer alone does not confirm account authorization. If the account tool reports an authorization error, reconnect and complete Exness sign-in. |
| Data for a specific trading account is missing | Check whether that account was selected during Exness authorization. Reauthorize the connection and include the account if needed. |
| Partnership data or a supported change is blocked | Check the Partnership access selected during authorization: **Read-only** for viewing data or **Full access** for supported changes. Reauthorize with the access you need. |
| A tool returns an error | Check the account, dates, and filters you requested. If the error persists, save the tool name and error message for [Exness support](https://www.exness.com/contact/). For API-specific fields and limits, see the [Trading](https://www.exness-api.com/trading/get-started) or [Partnership](https://www.exness-api.com/partnership/get-started) guides. |

Before repeating a change

If a tool may have changed data but returned an error, check the current state before asking the assistant to run it again.

When contacting support, include the assistant and connection method you used, the step that failed, and the error message. Include the tool name if a tool failed. Do not include passwords, API keys, tokens, or authorization callback URLs.

For setup steps, return to [Connect Exness MCP](https://www.exness-api.com/ai-agents/exness-mcp/connect).
