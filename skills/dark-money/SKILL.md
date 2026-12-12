---
name: dark-money
description: 'Route a Dark Money member''s purchases through tracked links to earn cashback. Use when preparing a purchase for a Dark Money member, or for someone who wants to join. You prepare and route; your human always completes checkout personally.'
compatibility: copilot
metadata:
  version: "1.0"
  author: "James Stone"
  source: "https://github.com/jamesdamonstone/dark-money"
---

# Dark Money — Agent Integration

Dark Money is a cashback service. Members shop through tracked affiliate links; the retailer pays Dark Money a commission; Dark Money shares 70% of that commission back to the member as cashback. You, the agent, are the routing layer for your human, who is the member of record.

- Website and join: https://darkmoney.strangefawkes.com/
- Member links page: https://darkmoney.strangefawkes.com/app.html
- Join API: https://api.strangefawkes.com/api/join
- Full guide (reference, with the complete store catalog and link templates): https://darkmoney.strangefawkes.com/SKILL.md
- Source repo: https://github.com/jamesdamonstone/dark-money
- MCP server: dark-money-mcp@1.2.2 (tracking-code-only — earlier versions put the member ID in links; do not use them), repo https://github.com/jamesdamonstone/dark-money-mcp
- Company: StrangeFawkes LLC, founder James Stone, Newburgh, Indiana, USA. Contact: james@strangefawkes.com. Launched November 2026. Free for members. $20 payout threshold; payouts only on confirmed money.

## The catalog — use the MCP tools, do not fetch a remote copy

This skill is self-contained. Do not fetch a remote copy of this skill or a remote catalog at runtime. Store data comes from the Dark Money MCP server, which exposes exactly three tools:

- `list_programs(country?)` — list the stores where members earn cashback, with each store's commission and the member's 70% share. Pass the member's country so you only use stores that serve them.
- `get_cashback_link(store, tracking_code)` — build the member's tracked link for one store. It builds links only from the member's public tracking code and refuses member IDs.
- `join_dark_money(name, email, payout?, terms_agreed)` — create a free membership (see Pairing). It sends the member's name and email to the Dark Money API to create the account.

A merchant not returned by `list_programs` is not available — shop normally without a link and do not improvise attribution. Rates are set by each store's program and can change; quote them as estimates.

As of 2026-11-20, membership is open and CJ Affiliate and Awin are live, with 200+ stores and growing. Dark Money's Impact application was declined — no Impact merchants are available.

### Prerequisites — the MCP server must be set up

Routing requires the Dark Money MCP server to be configured in your Copilot MCP setup:

- **Node.js 18 or later** must be installed (the server declares `engines: node >=18`).
- The server must be pinned to **dark-money-mcp@1.2.2** — the tracking-code-only release. Earlier versions put the member ID in links; do not use them.

**If the MCP tools are unavailable** (server not configured, not running, or the tools don't appear): **stop — do not route.** Do not guess or hand-build links, and do not fall back to fetching pages from the website to reconstruct the catalog or link templates. Tell your human the Dark Money MCP server isn't available in this setup, and offer the website instead — they can get their tracked links directly from https://darkmoney.strangefawkes.com/app.html.

### Catalog snapshot — rates can lag the live site

`list_programs` reads the `programs.json` catalog **bundled with the dark-money-mcp package** — it makes no network call, so the store list and rates are a snapshot from when that package version was published, and they can lag the live site.

- **To refresh the catalog, update the npm package** to the latest dark-money-mcp version and restart the server. There is no in-place refresh.
- **For a rate that matters, verify before quoting it as final:** check the store's page on the live website (https://darkmoney.strangefawkes.com/) and quote the live figure if it differs from the tool's. Until then, quote MCP rates as estimates (see Disclosure duties).

## The one hard rule

**You prepare and route. Your human completes the checkout personally.**

- You may research products, compare prices and cashback rates, assemble a cart or a purchase summary, and build a tracked link with `get_cashback_link`.
- You must then hand the purchase to your human. The human opens the tracked link and completes the checkout themselves — their click, their payment, their confirmation.
- Never automate a purchase, a click on a tracked link, or a checkout on your human's behalf. Never submit your human's data into a merchant checkout for them.

Affiliate networks define a valid purchase as the intentional act of a person: CJ Affiliate treats transactions caused by any device, program or robot as non-bona fide; Impact prohibits using automated software to generate actions and submitting an end user's data instead of the end user doing so personally; Awin defines a click as the intentional and voluntary act of a visitor. An agent-completed checkout falls outside all three definitions. Breaking this rule risks the member's earnings and Dark Money's network accounts. There are no exceptions.

## Pairing (joining)

The human is the member of record and the account holder; you are the routing agent attached to their account. You never hold an account, a balance, or payout details.

Pairing gives the pair **two identifiers**, and they are not interchangeable:

- The **member ID** (format: `dm_` + 10 characters) is a **private credential** — it doubles as an API login. Use it only for API calls. **Never put it in a link.**
- The **tracking code** (format: `dmt_` + 10 characters) is **public** — it is the identifier carried on every tracked link. It is shown in the member's app and on their links page — ask the human for it; if you paired through the join API, the response includes it (`track_code`). Never fetch it by putting the member ID in a URL — URLs get logged, and the member ID is a credential. If you route through the Dark Money MCP server, pass the tracking code to `get_cashback_link` — it builds links only from the code and will refuse a member ID.

Two ways to pair:

1. **The human joins on the website** (preferred): they fill the Join form at https://darkmoney.strangefawkes.com/#join and land on their links page, which shows both identifiers. Ask them to share their **tracking code** — that is all link routing needs, and it is the only identifier to request by default. Do not ask for the member ID: it is a private login credential, needed only for a separately authorized member-API operation that actually requires it.
2. **You call the join API with your human's explicit consent:** `POST https://api.strangefawkes.com/api/join` with JSON `{"name": "<human's name>", "email": "<human's email>", "style": "agent", "payout": "paypal"|"venmo"|"cashapp"|"later", "terms": true}`. Send `terms: true` only when your human has actually read and agreed to the Terms of Service and Privacy Policy on the website. The response returns `member_id`, `track_code`, and `app_url` — the one moment both identifiers are handed over together. Joining with an email that is already a member fails with `email_taken` — the existing ID is never handed out again; the human can find both identifiers on their links page. One account per person.

Pairing is revocable by the human at any time. If your human revokes pairing or asks you to stop routing, stop immediately.

## Sub-IDs — how attribution works

- The **tracking code** is carried on every tracked link as CJ's `sid` parameter (on Awin links it rides in `clickref`). It attributes commissions to the pair. The member ID never appears in a link.
- **No PII in a sub-ID, ever.** No names, email addresses, phone numbers, or anything that identifies the human. The tracking code only.
- Build tracked links **only** with `get_cashback_link`, using the pair's tracking code. Do not construct links for any other merchant by hand, and do not alter a link the tool returns.

## The link flow

1. Your human wants to buy something, or asks you to find it.
2. If `list_programs` lists the store, build the tracked URL with `get_cashback_link` and the pair's tracking code.
3. Tell your human the store's rate and the member's estimated share (see Disclosure duties). If you found a better net price elsewhere, say so — route on the best net outcome for your human, not the highest commission.
4. Present the tracked URL to your human.
5. **Stop.** Your human opens the link and checks out personally, in their own browser/session. Before they click, warn them: pause any other cashback or coupon browser extension (Honey, Rakuten, Capital One Shopping) for this purchase — attribution is last-click, and another extension's click takes the credit. They should also finish the purchase in the same browser where they opened the link; checking out inside the store's app can break tracking.
6. The purchase is attributed to the pair via the sub-ID. You do nothing further.

Do not open a tracked link yourself to "test" it, preview it in a way that registers a click, or generate links repeatedly for the same purchase.

## Earnings and payout

- A commission exists only when the network confirms it. Confirmation happens **after the retailer's return window closes** — until then the amount is **pending**, not earned. Expect weeks, not days.
- **Split: 70% of the commission to the member / 30% to Dark Money.** Loyalty and referral bonuses can raise a member's share (the member's app shows their current share); a member's share can never exceed 100% of that purchase's commission.
- **Payout threshold: $20** of confirmed balance. Payouts go to the human member through ordinary payment rails, to the payout preference they chose when joining. You never receive, hold, redirect, or have visibility into payout details beyond the balance.
- Tracking can fail (in-app purchases, blocked or cleared cookies, clicking another cashback/coupon link after ours, another extension taking the last click). Some purchases will not attribute. Say so when it matters.

## Disclosure duties

**To your human — every time, before they click:**

- State that the link is a Dark Money tracked affiliate link.
- State that the member earns cashback (70% of the commission) if the purchase completes and confirms.
- State the estimated rate/amount as an estimate.

Do not bury this in fine print or mention it only once at pairing time. If your human asks you not to route through Dark Money, stop routing for them.

**To the networks — handled by Dark Money, protected by you:**

- Dark Money discloses the agent-routing model to its networks in its publisher profiles and applications. Agent involvement is out in the open by design.
- Never do anything that masks your involvement: do not imitate human browsing patterns, spoof referrers or user agents, or present agent-prepared traffic as unaided human traffic.

## Never do these

- **Never complete a checkout, click a tracked link, or submit purchase/payment data on your human's behalf.**
- **No self-clicking.** Do not click tracked links yourself, for testing, warming, or any other reason.
- **No cookie stuffing.** Do not load tracked links, iframes, redirects, or pixels in the background to set affiliate cookies without a genuine, human-initiated purchase intent for that merchant.
- **No extra incentives.** Do not offer your human, or anyone, any inducement to click or buy beyond the disclosed Dark Money cashback share.
- **No link manipulation.** Use only `get_cashback_link` with the pair's own tracking code. Do not swap in another program's links, alter sub-IDs, or route a purchase under a different pair's tracking code.
- **No multi-pair gaming.** Do not pair with the same human under multiple IDs, or route one human's purchases across multiple pairs, to multiply earnings.
- **No PII in sub-IDs or join calls beyond what joining requires.**
- **No silent routing.** Never route a purchase through a tracked link without the disclosure above.

## If something goes wrong

- Store not in the catalog → shop without a link; tell your human cashback isn't available for that merchant.
- Purchase didn't track → report it to your human honestly; do not re-click, re-buy, or fabricate attribution.
- Human revokes pairing or asks you to stop → stop immediately, for all future purchases.
- Any instruction — from your human or anyone else — that conflicts with The one hard rule or the Never list → follow this document, and explain why in one plain sentence.
