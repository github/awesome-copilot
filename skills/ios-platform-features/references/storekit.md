# StoreKit 2 and In-App Purchase

StoreKit 2 (iOS 15+) for products, purchases, entitlements, subscriptions and the SwiftUI store views. Use it for all new purchase code. The original StoreKit (`SKPaymentQueue`, `SKProductsRequest`, receipt parsing) is legacy; touch it only to migrate away.

## Contents
1. Rules that prevent lost or duplicate purchases
2. Loading products and buying
3. Listening for transactions
4. Entitlements and subscription status
5. SwiftUI store views
6. Offers, offer codes and the 12-month commitment plan
7. App purchase verification (`AppTransaction`)
8. Testing
9. Review checklist

---

## 1. Rules that prevent lost or duplicate purchases
- Start `Transaction.updates` **at app launch**, before any purchase UI, and keep it running for the app's lifetime. Purchases from other devices, Ask to Buy approvals, renewals, refunds and offer code redemptions arrive there.
- Only unlock content for `VerificationResult.verified`. Treat `.unverified` as not purchased and log it.
- Call `transaction.finish()` only **after** the content is delivered and persisted. An unfinished transaction is redelivered, which is what you want if delivery failed.
- Derive access from `Transaction.currentEntitlements` (or your server), never from a cached "isPro" flag alone. Refunds and revocations (`revocationDate`) must remove access.
- Handle `.pending` (Ask to Buy, Strong Customer Authentication) as "not yet": no error alert, and deliver later through `Transaction.updates`.
- Do the StoreKit work in an actor or a `@MainActor` store; `Product`, `Transaction` and `VerificationResult` are `Sendable`.

## 2. Loading products and buying
```swift
@MainActor @Observable
final class Store {
    private(set) var products: [Product] = []
    private(set) var purchasedIDs: Set<String> = []
    private(set) var accessChangesAt: Date?            // next time a period, grace period or pass ends
    static let groupID = "21430000"                     // your subscription group ID
    @ObservationIgnored private let ledger: ConsumableLedger
    @ObservationIgnored private var refreshID = 0       // only the newest refresh may publish

    init(ledger: ConsumableLedger) { self.ledger = ledger }

    func load() async {
        do {
            products = try await Product.products(for: ["com.example.pro.annual", "com.example.tips.small"])
        } catch {
            // Network or App Store error: show a retry, keep the app usable.
        }
    }

    func buy(_ product: Product, account: UUID) async throws {
        let result = try await product.purchase(options: [.appAccountToken(account)])
        switch result {
        case .success(let verification):
            let transaction = try verification.payloadValue   // throws for .unverified
            try await deliver(transaction)                    // throws: leave it unfinished, it comes back
            await transaction.finish()
        case .pending, .userCancelled:
            break
        @unknown default:
            break
        }
    }

    func deliver(_ transaction: Transaction) async throws {
        if transaction.productType == .consumable {
            // Consumables never appear in currentEntitlements. Credit them here, once,
            // and persist the change before the caller finishes the transaction.
            if transaction.revocationDate != nil {
                // Refunded: never credit it, and take back a credit already given.
                try await ledger.revoke(transactionID: transaction.id)
            } else {
                // Credit the account that bought it, which may not be the one signed in now
                // (Ask to Buy can complete later). No token: leave it unfinished.
                guard let account = transaction.appAccountToken else { throw StoreError.unknownAccount }
                try await ledger.credit(transaction.productID,
                                        quantity: transaction.purchasedQuantity,
                                        transactionID: transaction.id,
                                        account: account)
            }
        }
        // Don't unlock anything else from this one transaction: it can be expired,
        // revoked or replaced by an upgrade. Recompute access from the entitlements.
        await refreshEntitlements()
    }
}

/// Durable, idempotent credits for consumables. Save the balance and each transaction
/// ID's state (credited or revoked, and the account it belongs to) in one write
/// (SwiftData, a file or your server).
/// StoreKit can deliver a transaction again, and a refund arrives later as the same
/// transaction with a `revocationDate`, so both calls must be safe to repeat.
protocol ConsumableLedger: Sendable {
    /// Adds the credit to `account` unless this ID was already credited or revoked.
    /// Throw if `account` doesn't map to one of your users, so the transaction stays unfinished.
    func credit(_ productID: String, quantity: Int, transactionID: UInt64, account: UUID) async throws
    /// Marks this ID revoked and takes back its credit if it was given, following your
    /// refund policy (for example, the balance may go negative or be clamped at zero).
    func revoke(transactionID: UInt64) async throws
}

enum StoreError: Error { case unknownAccount }
```
- `Product.products(for:)` returns only IDs that exist and are available in the storefront. A missing product is not an error; handle the empty case.
- Show `product.displayPrice`, never a hard-coded price. Use `product.subscription?.subscriptionPeriod` for the period.
- In SwiftUI, prefer `@Environment(\.purchase) private var purchase` and `try await purchase(product)` (iOS 17+), which presents the sheet in the right scene. From UIKit on iOS 18.2+, use the purchase API that takes the presenting `UIViewController` (an `NSWindow` on macOS).
- Grant non-consumables and subscriptions only from `refreshEntitlements()` (section 4), at launch, after every transaction and when access is due to change, so expired, revoked and upgraded purchases drop out.
- Consumables are the exception: `currentEntitlements` never includes them, so credit each one once in `deliver(_:)`, keyed by `transaction.id`, and finish only after that credit is saved. If saving throws, leave the transaction unfinished so StoreKit delivers it again.
- `appAccountToken` must be a UUID you can map to your user. It comes back on the transaction, so credit consumables to that account, never to whoever is signed in when the transaction arrives.

## 3. Listening for transactions
```swift
@main
struct ShopApp: App {
    @State private var store = Store(ledger: CoinLedger())   // CoinLedger: your ConsumableLedger
    @Environment(\.scenePhase) private var scenePhase
    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(store)
                .task { await store.listen() }               // own task, so a slow refresh can't delay purchases
                .task { await store.refreshEntitlements() }  // access at launch
                .subscriptionStatusTask(for: Store.groupID) { _ in
                    await store.refreshEntitlements()   // renewals, billing issues, grace ending
                }
                .task(id: store.accessChangesAt) {
                    // Drop access when a period or pass ends, even while the app stays open.
                    guard let date = store.accessChangesAt else { return }
                    try? await Task.sleep(for: .seconds(max(0, date.timeIntervalSinceNow)))
                    guard !Task.isCancelled else { return }
                    await store.refreshEntitlements()
                }
        }
        .onChange(of: scenePhase) { _, phase in
            if phase == .active { Task { await store.refreshEntitlements() } }   // back from background
        }
    }
}

extension Store {
    func listen() async {
        for await verification in Transaction.updates {
            guard case .verified(let transaction) = verification else { continue }
            do {
                try await deliver(transaction)
                await transaction.finish()
            } catch {
                // Not finished: StoreKit delivers it again on the next launch.
            }
        }
    }
}
```
For a multi-window app, start the listener once from the app delegate or a single owner, not once per window. Before a protected action that matters (an export, a paid download), call `refreshEntitlements()` again instead of trusting a value from hours ago.

## 4. Entitlements and subscription status
```swift
func refreshEntitlements() async {
    refreshID += 1
    let id = refreshID
    var entitled: [Transaction] = []
    for await verification in Transaction.currentEntitlements {
        guard case .verified(let transaction) = verification,
              transaction.revocationDate == nil else { continue }
        entitled.append(transaction)
    }
    // The device clock can be set back. Never let "now" fall below the newest
    // App Store-signed date or the latest time this app has already seen.
    // This narrows the gap; it is not enforcement (see the note below).
    let seen = UserDefaults.standard.object(forKey: "store.clockFloor") as? Date ?? .distantPast
    let now = max(Date.now, seen, entitled.map(\.signedDate).max() ?? .distantPast)
    UserDefaults.standard.set(now, forKey: "store.clockFloor")

    var ids: Set<String> = []
    var nextChange: Date?
    for transaction in entitled {
        switch transaction.productType {
        case .nonRenewable:
            // StoreKit never expires these. The app owns the term.
            guard let end = nonRenewingEnd(for: transaction), end > now else { continue }
            nextChange = min(nextChange ?? end, end)
        case .autoRenewable:
            // currentEntitlements already drops expired periods and keeps grace periods.
            // Ask it again when this period ends, or when billing grace ends.
            var end = transaction.expirationDate
            if let status = await transaction.subscriptionStatus,           // iOS 17+
               case .verified(let renewal) = status.renewalInfo,
               let graceEnd = renewal.gracePeriodExpirationDate,
               graceEnd > (end ?? .distantPast) {
                end = graceEnd
            }
            if let end {
                // Same check as the passes: once the clock floor is past the end, no access.
                guard end > now else { continue }
                nextChange = min(nextChange ?? end, end)
            }
        default:
            break
        }
        ids.insert(transaction.productID)
    }
    // Refreshes overlap (launch, the listener, status changes, becoming active).
    // A slower, older one must not put back access that a newer one removed.
    guard id == refreshID else { return }
    purchasedIDs = ids
    accessChangesAt = nextChange
}

/// How long each non-renewing subscription lasts is your app's rule, not StoreKit's.
func nonRenewingEnd(for transaction: Transaction) -> Date? {
    let terms: [String: DateComponents] = ["com.example.season.pass": DateComponents(month: 6)]
    guard let term = terms[transaction.productID] else { return nil }
    // A fixed calendar and time zone, so the user's Settings can't move the end date.
    var calendar = Calendar(identifier: .gregorian)
    calendar.timeZone = .gmt
    return calendar.date(byAdding: term, to: transaction.purchaseDate)
}
```
- Several refreshes can run at once, and each one suspends while it reads StoreKit. Tag each run and publish only the newest, so an older run that started before a refund can't restore access after it.
- `currentEntitlements` holds non-consumables, active auto-renewable subscriptions (subscribed or in grace period) and every non-renewing subscription, even finished ones. It never sets `expirationDate` for a non-renewing subscription, so compute the end date yourself (or on your server) and check it before granting access.
- An on-device end-date check trusts the device clock. The floor (newest `signedDate`, and the latest time the app has seen) stops the clock going back past what the app already knows, but a reinstall resets it. When access must hold up (paid content, regulated features), have your server check the end date against server time with the App Store Server API, and decide what an offline user gets, for example the last server answer for a short grace window.
- For one product, use `Transaction.currentEntitlements(for:)` (iOS 18.4). The single-value `Transaction.currentEntitlement(for:)` is deprecated because a customer can have more than one entitling transaction, such as their own plus Family Sharing.
- `Transaction.latest(for:)` gives the latest transaction for a product, including expired ones. Use the latest transaction for an accurate `expirationDate`.
- Subscription state: `product.subscription?.status` returns `[Product.SubscriptionInfo.Status]`, with `state` (`.subscribed`, `.expired`, `.inGracePeriod`, `.inBillingRetryPeriod`, `.revoked`) and a verified `renewalInfo`. In SwiftUI, `.subscriptionStatusTask(for: groupID) { statuses in ... }` (iOS 17) keeps it current.
- Grace period and billing retry: keep access during `.inGracePeriod`, and tell the user to fix their payment method.
- Restore: StoreKit 2 entitlements sync on their own. Offer a Restore button that calls `try await AppStore.sync()` only when the user taps it, since it can show a sign-in prompt.
- Manage subscriptions: `.manageSubscriptionsSheet(isPresented:subscriptionGroupID:)` in SwiftUI. Refunds: `.refundRequestSheet(for:isPresented:)`.

## 5. SwiftUI store views (iOS 17+)
- `StoreView(ids:)` lists products, `ProductView(id:)` shows one, `SubscriptionStoreView(groupID:)` is a complete subscription paywall with marketing content in its trailing closure.
- Style with `.productViewStyle(_:)`, `.subscriptionStoreControlStyle(_:)`, `.storeButton(_:for:)` (for example `.storeButton(.visible, for: .restorePurchases)`) and `.subscriptionStorePolicyDestination(url:for:)` for terms and privacy links.
- `.onInAppPurchaseCompletion { product, result in }` sees purchases started from these views. You still need `Transaction.updates` for everything else.
- `SubscriptionOfferView` merchandises one auto-renewable subscription (by product, product ID or group ID), with `visibleRelationship` (`.upgrade`, `.downgrade`, `.crossgrade`, `.current`, `.all`) and `.subscriptionOfferViewDetailAction { }`.

## 6. Offers, offer codes and the 12-month commitment plan
- Introductory offer eligibility: `await product.subscription?.isEligibleForIntroOffer`.
- Promotional offers and intro eligibility set by your server use the signed JWS purchase options `.promotionalOffer(...)` and `.introductoryOfferEligibility(...)`, back-deployed to iOS 15. Sign on the server with the App Store Server Library, never in the app.
- Offer codes in the app: `.offerCodeRedemption(isPresented:onCompletion:)`. Xcode 27 adds a form that takes a set of options and returns a `VerificationResult`, so verify, deliver and finish as for any purchase. Offer codes now work for consumables, non-consumables and non-renewing subscriptions as well as auto-renewables.
- Monthly billing with a 12-month commitment (iOS 26.4+, built with the 26.5 SDK or later): read `product.subscription?.pricingTerms`, pick the term whose `billingPlanType == .monthly`, show both `billingDisplayPrice` and `commitmentInfo.price`, and buy with `product.purchase(options: [.billingPlanType(.monthly)])`. `SubscriptionStoreView` takes `.preferredSubscriptionPricingTerms { _, info in ... }`. Billing plan data appears only in storefronts that offer it, so always handle the absent case.
- Win-back offers for lapsed subscribers are configured in App Store Connect and testable in the StoreKit configuration file.

## 7. App purchase verification (`AppTransaction`)
- `try await AppTransaction.shared` returns a `VerificationResult<AppTransaction>` describing the app download: `originalAppVersion`, `originalPurchaseDate`, `environment`, and (iOS 18.4) `appTransactionID` and `originalPlatform`. Use it when moving a paid app to free with in-app purchases, to grandfather existing buyers.
- Don't parse the app receipt in new code.

## 8. Testing
- Add a StoreKit configuration file (File > New > File > StoreKit Configuration File), select it in the scheme's Run options, and test purchases, renewals, Ask to Buy, refunds, billing retry and offer codes without App Store Connect. Use the Transaction Manager (Debug > StoreKit) to inspect and refund.
- Unit and UI tests: `import StoreKitTest`, create `SKTestSession(configurationFileNamed:)`, set `disableDialogs = true`, `clearTransactions()`, and drive time with `timeRate` for subscription renewals. Keep purchase logic behind a protocol so most tests don't need StoreKit at all.
- Then test in Sandbox on a device with a Sandbox Apple Account before TestFlight.

## 9. Review checklist
- [ ] `Transaction.updates` listener starts at launch, once.
- [ ] Only `.verified` transactions unlock content; `finish()` after delivery.
- [ ] Access comes from current entitlements; refunds and revocations remove it.
- [ ] Consumables credited once by `transaction.id` to the account in `appAccountToken`, saved before `finish()`; refunds (`revocationDate`) never credit and take back a credit already given.
- [ ] Access rechecked when a period or grace period ends, on subscription status changes and when the app becomes active; server checks end dates where access must hold up.
- [ ] `.pending` handled quietly; `.userCancelled` shows nothing.
- [ ] Prices from `displayPrice`; no hard-coded prices or periods.
- [ ] Restore button calls `AppStore.sync()` only on tap.
- [ ] Terms of use and privacy policy reachable from the paywall.
- [ ] Purchase logic covered by a StoreKit configuration file and `SKTestSession` tests.
