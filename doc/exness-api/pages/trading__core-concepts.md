---
title: "Core Concepts"
source: "https://www.exness-api.com/trading/core-concepts"
retrieved: "2026-12-16"
---

# Core Concepts

A consolidated map of the trading entities and risk concepts used across the API.

## Core trading entities

- •

  AccountsAccount trading details, trading status, leverage, margin call, stop out, and account currency. Accounts matter because every trading and market-data workflow is scoped to account permissions.
- •

  OrdersOrders are trading instructions, including pending orders and SLTP objects. They matter because they represent client intent before or during execution.
- •

  PositionsPositions are open market exposure created by executed trading operations. They matter for PnL, margin, and close/modify workflows.
- •

  DealsDeals are execution results and balance-affecting financial events. They matter for history, realized PnL, and reconciliation.
- •

  Market DataMarket Data includes candles, ticks, instrument updates, and trading-related events. It matters for pricing, charts, and strategy decisions.
- •

  Margin & LeverageMargin and leverage determine how much exposure can be opened and maintained. They matter for no-money errors, margin calls, and stop out.
- •

  High Margin Requirements (HMR)HMR periods may cap leverage for affected instruments. HMR matters because margin can change during high-risk periods.

## Related guides

| Concept | Related guide | Reference |
| --- | --- | --- |
| Accounts | [Send Your First Request](https://www.exness-api.com/trading/get-started/send-first-request) | [Get account details](https://www.exness-api.com/reference/trading/get-account-details) |
| Orders / Positions | [Place Your First Trade](https://www.exness-api.com/trading/get-started/place-first-trade) | Generated trading endpoints in API Reference. |
| Deals | [Runtime Semantics](https://www.exness-api.com/trading/guides/runtime-semantics) | Generated history endpoints in API Reference. |
| Market Data | [Subscribe to Market Data](https://www.exness-api.com/trading/get-started/subscribe-to-websocket-events) | Generated WebSocket/reference section. |
| Margin & HMR | [Formulas & Calculations](https://www.exness-api.com/trading/guides/formulas-calculations) | Generated configuration/instrument schemas. |
