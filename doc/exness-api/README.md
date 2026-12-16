---
title: "Exness API Documentation Snapshot"
source: "https://www.exness-api.com/"
retrieved: "2026-12-16"
---

# Exness API Documentation Snapshot

This directory contains a local, English-only snapshot of the Exness API Developer Portal at https://www.exness-api.com. The original documentation has not been translated.

## Contents

- [`index.md`](index.md) — links to every captured page, grouped by product area.
- [`pages/`](pages/) — 162 API documentation pages converted from the portal's source HTML to Markdown. Tables, code blocks, code-language tabs, response-status tabs, links, and images are preserved. Each file records its original URL in the front matter.
- [`exness-api-complete.md`](exness-api-complete.md) — the portal's official consolidated documentation file (`llms-full.txt`) reproduced verbatim as Markdown.
- [`llms.txt`](llms.txt) — the portal's official documentation index file.
- [`openapi/`](openapi/) — the four official OpenAPI 3.1 specifications, stored both as raw YAML and as Markdown wrappers containing the complete YAML text.
- [`source-sitemap.xml`](source-sitemap.xml) — the source sitemap used to enumerate the 162 pages.

## OpenAPI specifications

- [Trader API](openapi/trading.public.md) · [raw YAML](openapi/trading.public.yaml)
- [Account API](openapi/account.public.md) · [raw YAML](openapi/account.public.yaml)
- [Partner API](openapi/partnership.public.md) · [raw YAML](openapi/partnership.public.yaml)
- [Payments API](openapi/payments.public.md) · [raw YAML](openapi/payments.public.yaml)

The reference pages' request and response schema tables are rendered dynamically in the browser. The raw OpenAPI specifications are included so that the complete schemas, parameters, responses, and error definitions remain available offline.

## Source fidelity

Page text, code samples, tables, and links were extracted from the server-rendered portal HTML. The consolidated documentation file and OpenAPI specifications are copied byte-for-byte from the official site. No Chinese translation or editorial rewriting was applied to the documentation content.
