---
name: securepayapi-checkout
description: Integrate one-time card payments with securepayAPI (securepayapi.com) - create a Payment Intent on the server, mount the embedded widget in the browser, confirm the payment before fulfilment. Use when adding, reviewing or debugging a securepayAPI payment integration, or when a task mentions securepayapi, checkout.securepayapi.com, sp_secret_ or sp_client_ keys.
---

# securepayAPI checkout integration

How to write and check a securepayAPI card payment. This skill helps write
code for one-time payments through the embedded widget; it does not take
payments itself. Hosted checkout pages and subscriptions have their own
documentation, linked at the end. It is maintained by securepayAPI, the
company that runs the service.

securepayAPI (securepayapi.com, United States) is not SecurePay Australia.
Public libraries named just `securepay` belong to other companies and do not
talk to this API.

## Requirements

- securepayAPI is a commercial service. A merchant account supplies the API
  keys; reading the documentation needs none.
- A server is required: the secret key must never reach a browser.
- The domain that shows the widget must be registered on the account. The
  account's own website and its subdomains are; securepayAPI adds any other on
  request, `localhost` with its port included.
- Building and testing happen in sandbox mode, which moves no money.

## The flow

1. **Server**: freeze the order, check that it is priced in USD, then create a
   payment intent with the secret key and the order's exact amount. Store the
   intent `id` on the order and hand the `client_secret` to that customer's
   page.
2. **Browser**: mount the widget with the publishable key and the
   `client_secret`. The card is typed into an iframe served by securepayAPI,
   and 3-D Secure runs inside it, so card data never reaches the merchant.
3. **Server**: read the intent back and fulfil only a live, matching payment. Run
   this check from the server's own triggers too, not only from the browser
   callback: the customer may close the page right after paying.

The base URL is `https://checkout.securepayapi.com`. Keys come from the
dashboard: `sp_client_...` is publishable, `sp_secret_...` stays on the server.

### 1. Create the intent (server)

```js
// order was claimed and frozen first, see "Rules that decide money"
if (order.currency !== 'USD') throw new Error('securepayAPI charges USD only');

// secretKey and paymentMode ('sandbox' or 'live') come from the server's own
// configuration; steps 1 and 3 use the same paymentMode
const r = await fetch('https://checkout.securepayapi.com/api/v1/payment-intents', {
  method: 'POST',
  headers: { Authorization: 'Bearer ' + secretKey, 'Content-Type': 'application/json' },
  body: JSON.stringify({
    amount: order.amount,         // in cents: 2000 is 20.00 USD
    currency: 'USD',              // USD only
    externalid: 'shop-order-123', // optional, max 128 characters
    notify_url: 'https://example.com/securepay/notify', // public https host, triggers step 3
    mode: paymentMode,            // fixed at creation
  }),
});
if (!r.ok) throw new Error('intent not created: HTTP ' + r.status);
const intent = await r.json(); // { id, client_secret, amount, currency, status, mode }
// no expires_at here: only the read answer in step 3 has it
```

### 2. Mount the widget (browser)

```html
<script src="https://checkout.securepayapi.com/sdk/v1/securepay.js"></script>
<div id="pay"></div>
<script>
  SecurePay('sp_client_...').mount('#pay', {
    clientSecret: 'pi_..._secret_...',
    onSuccess: function (r) { /* r.intentId; r.status is 'succeeded' or 'pending' */ },
    onError:   function (e) { /* show e.message */ }
  });
</script>
```

The page must be on a domain registered for the account, port included. This
applies to localhost too. Elsewhere the widget answers `origin_not_allowed`.

### 3. Confirm (server)

```js
const r = await fetch(
  'https://checkout.securepayapi.com/api/v1/payment-intents/' + order.intentId,
  { headers: { Authorization: 'Bearer ' + secretKey } });
if (!r.ok) throw new Error('intent not read: HTTP ' + r.status); // unknown, not unpaid
const pi = await r.json(); // the fields above without client_secret, plus expires_at
const matches = pi.amount === order.amount && order.currency === 'USD'
  && pi.currency === order.currency && pi.mode === paymentMode;

let result;
if (pi.status === 'succeeded' && !matches) result = 'mismatch';
else if (pi.status === 'succeeded') result = pi.mode === 'live' ? 'paid' : 'test_paid';
else if (pi.status === 'processing') result = 'processing';
else if (pi.status === 'requires_payment' || pi.status === 'failed') result = 'unpaid';
else throw new Error('unknown intent status: ' + pi.status); // not unpaid
```

| Result | What to do |
| --- | --- |
| `paid` | Real money, the right payment. Fulfil once |
| `test_paid` | A sandbox payment, no money moved. Mark the order as a test, never ship or activate anything for it |
| `mismatch` | The payment succeeded but is not the one this order expects. Do not fulfil, alert a person |
| `processing` | Sent, not final. Do not fulfil and do not charge again, read it later |
| `unpaid` | Nothing was charged so far. The customer can still pay until `expires_at` |

Keep these results apart: a `mismatch` treated as `unpaid` hides a charge.

Run this one function from three places, and make fulfilment happen once:

- the request the page sends after `onSuccess`;
- the `notify_url` handler;
- a scheduled job that reads every stored intent whose order is still unpaid.
  Notifications stop after a few tries, so without this job a paid order can
  stay unfulfilled.

The job stops reading an intent only after one of these:

- the result is `paid`: fulfil;
- the result is `test_paid`: mark the order as a test, do not fulfil;
- the result is `mismatch`: alert a person. If the intent's `mode` is `live` the
  customer was charged, so that person honours or refunds it;
- it was read once more **after** `expires_at` and the result is `unpaid`:
  nothing was charged. A read made before expiry is not enough, the
  payment may have landed since.

An intent that still reads `processing` after `expires_at` is not final. Alert a
person once, do not mark the order unpaid, and keep reading it at growing
intervals until it reaches one of the results above. A read that fails is not an
answer either: try it again.

Take `expires_at` from the read answer (`pi.expires_at`). The create answer does
not have it, and a check against the missing field never fires. A mock provider
in tests must leave it out of the create answer too.

"Alert a person" means a message someone receives, such as an email or a chat
message. A flag in memory or a line in a log is not one.

## Intent statuses

An expired intent has no status of its own: compare `expires_at` with the clock.

| Status | Meaning | What to do |
| --- | --- | --- |
| `requires_payment` | Nothing was charged; also while the customer is still paying | Keep the widget open, the customer can pay |
| `processing` | The charge was sent, the result is not final | Do not fulfil and do not ask for payment again; read it later |
| `succeeded` | The payment was captured; in sandbox no money moved | Act on the result of step 3 |
| `failed` | The last charge was declined, nothing was taken | The same intent takes another card |

## Rules that decide money

- **The server decides the money.** Amount, currency and live/sandbox are fixed
  when the backend creates the intent. Never put them under the control of page
  code or a URL.
- **The browser's "success" is not evidence.** Fulfil only after step 3.
- **`status: 'pending'` in the browser means "do not ask for money again".**
  Show "being confirmed" and let the server read the intent. Treating pending
  as a failure is how a shopper pays twice.
- **An intent that reads `processing` means the charge was sent.** It is neither
  paid nor unpaid; read it again later.
- **Confirm the intent you stored on the order**, never an id the browser sends.
- **Creating an intent has no idempotency key, so keep one per order yourself.**
  Every call makes a new intent, and there is no lookup by order number. Claim
  the order atomically before the call (see the next rule), and give a
  repeated or concurrent request the stored intent. The `client_secret`
  is shown only in the create answer: store it with the `id`, protected like a
  password.
- **Freeze the order in the same transaction that claims it**, before its amount
  is read and the API is called. From then on reject changes to its items, total
  and currency. Otherwise a cart edit can land while the intent is being created,
  and the customer pays an amount that no longer matches the order.
- **A frozen order stays frozen.** The API cannot change an intent's amount or
  cancel it, so a page left open can still pay the old amount. If the cart must
  change, make a new order with its own intent and keep checking the old one. If
  the old one is paid, honour that order or refund it; never
  drop it silently.
- **A lost answer to a create call charges nothing.** An intent can be paid only
  with its `client_secret`, and that one never reached a page. Release the claim,
  keep the order frozen, and create again.
- **Reuse the stored intent for every attempt.** After a decline it reads
  `failed` and the same intent takes another card. It lives 7 days. Replace it
  only after `expires_at`, and never while it reads `processing` or
  `succeeded`: read it again right before replacing it, a status stored earlier
  is not enough. The scheduled job then watches the new intent.
- **Never remove or re-create the widget, change the `clientSecret` or navigate
  away while a payment is active**: a wallet sheet or a 3-D Secure challenge may
  be open inside the iframe.
- **Never log a `client_secret`, a key or card data.**

## Server-to-server messages

- **`notify_url`** receives a JSON POST `{ id, status, externalid }` with
  `succeeded` or `processing`. It is not signed: treat it as a hint and read the
  intent back. It is retried, so make the handler idempotent. Nothing is sent
  for a declined charge.
- **Webhooks** set up in the dashboard are signed and describe the transaction,
  not the intent. Verify the signature on the raw body with the webhook signing
  secret (not the API secret) and expect repeated and out-of-order deliveries.

## Limits to tell the user about

- USD only.
- Refunds, full or partial, are made from the server with the secret key: `POST /api/v1/payment-intents/{id}/refund` (https://doc.securepayapi.com/refunds).
- API keys, sandbox included, work only after the merchant's account passes
  document review.

## Before going live

Report each item to the user as done, not done or not applicable:

- the amount is computed on the server;
- the secret key is absent from page code, logs and the repository;
- `paymentMode` is `live` in production: the keys are the same in sandbox, so a
  shop left in sandbox takes public test cards and never gets a `paid` result;
- fulfilment depends on step 3 only, and runs once per order;
- an order is fulfilled even when the customer closes the page after paying;
- the order is frozen before its intent is created, and orders not in USD are
  refused;
- a charge that does not match its order, or stays `processing`, reaches a person;
- `pending` and `processing` never lead to a second charge;
- the live domain is registered for the account;
- a successful payment, a decline and a 3-D Secure payment were tried in
  sandbox mode.

## Reference documentation

For field lists, test cards, error codes and topics this skill only touches:

- Payment Intents: https://doc.securepayapi.com/payment-intents
- API reference: https://doc.securepayapi.com/api-reference
- Webhooks: https://doc.securepayapi.com/webhooks
- Subscriptions: https://doc.securepayapi.com/recurring-payments
- Hosted checkout: https://doc.securepayapi.com/hosted-checkout
- Sandbox and test cards: https://doc.securepayapi.com/sandbox
- All pages: https://doc.securepayapi.com

When a field or route is not documented, say so to the user instead of guessing.
