# Standard roles that combine sensitive duties

Read from the shipped metadata of application builds 10.0.2790.83 and 10.0.2790.105. Use this to say where the risk most likely is, then confirm it in the target version and environment.

**A role that is not listed here was not checked. That does not mean it is clean.**

| Standard role | Can do | Conflict to raise |
|---|---|---|
| Accounts payable manager (`VendInvoiceAccountsPayableManager`) | Maintain vendors and their bank accounts, enter vendor invoices, approve vendor invoices, approve vendor payments | One person can change a vendor, enter and approve its invoice, and approve the payment |
| Accounting supervisor (`LedgerAccountingSupervisor`) | Enter and post general journals, approve general journals. Enter **and** approve allocation and elimination journals | Enters and approves the same journal |
| Accounting manager (`LedgerAccountingManager`) | Maintain vendors and their bank accounts, approve vendor invoices, approve general journals. Enter **and** approve allocation and elimination journals | Changes a vendor and approves its invoice. Enters and approves the same allocation or elimination journal |
| Purchasing agent (`VendPurchasingAgent`) | Maintain vendors and their bank accounts, approve purchase requisitions, change purchase orders, act on purchase order approvals | Creates a vendor, orders from it, and can approve if workflow assigns it |
| Buying agent (`TradeBuyingAgent`) | Change purchase orders, act on purchase order approvals, **post product receipts** | Changes an order, approves it if workflow assigns it, and records the goods as received |
| Purchasing manager (`TradePurchasingManager`) | Maintain vendors and their bank accounts, approve purchase requisitions, approve purchase orders with read-only access to the main order pages | Changes a vendor and approves orders to it |

These preparing roles hold the entry duty and **not** the matching approval duty. That is narrower than "cannot approve", so read the last column:

| Standard role | Can do | Does not hold | Still check |
|---|---|---|---|
| Accounts payable clerk (`VendInvoiceAccountsPayableClerk`) | Enter, submit and post vendor invoices | `VendInvoiceVendorInvoiceApprove` | Can use the **Invoice approval** journal, through the privilege `LedgerJournalTable4Maintain` assigned directly to the role |
| Accounts payable payments clerk (`PaymAccountsPayablePaymentsClerk`) | Prepare, generate and post vendor payments | `PaymVendorPaymentTransactionsApprove` | No vendor payment approval found anywhere in the role |
| Accountant (`LedgerAccountant`) | Enter, submit and post general journals | `LedgerLedgerTransactionsApprove` | No general journal approval found anywhere in the role. It does hold workflow approval for bank reconciliations and fixed assets |

**All three can also post what they enter.** If no approval step is required for that document or journal name, nothing separates entering from posting. Check that before you call the separation effective.

The Accounts payable manager does **not** hold the payment preparation duty, `PaymVendorPaymentsMaintain`. The Accounting manager does **not** hold the general journal entry duty, `LedgerJournalsAndTransactionsMaintain`.

## Duties behind the tables

| Duty | What it grants here |
|---|---|
| `VendVendorMasterMaintain` | Maintain vendors, including `VendBankAccountsMaintain` for bank accounts |
| `VendInvoiceVendorInvoicesMaintain` | Enter, submit and post vendor invoices |
| `VendInvoiceVendorInvoiceApprove` | Approve vendor invoices in workflow, and use the Invoice approval journal |
| `PaymVendorPaymentsMaintain` | Prepare, generate and post vendor payments |
| `PaymVendorPaymentTransactionsApprove` | Approve vendor payments in workflow |
| `LedgerJournalsAndTransactionsMaintain` | Enter, submit and post general journals |
| `LedgerLedgerTransactionsApprove` | Approve general and allocation journals in workflow |
| `LedgerAllocationJournalsAndTransactionsMaintain` | Enter allocation journals |
| `LedgerClosingTransactionsMaintain`, `LedgerClosingTransactionsApprove` | Enter, and approve in workflow, elimination journals |
| `PurchReqPurchaseRequisitionApprove` | Approve purchase requisitions in workflow |
| `PurchOrderMaintain` | Change purchase orders, and approve them in workflow |
| `PurchOrderApprove` | Approve purchase orders, with read-only access to the main order pages |
| `PurchPackingSlipMaintain` | Post product receipts |

## How far this check went

All nine roles were traced in full, through duties and through privileges assigned directly, to the pages and actions named in the tables above. **Other activities were not checked**, so open the whole role before signing it off.

`PurchTableDetailsView`, the "view" privilege for purchase orders, is read-only on the main order pages but grants full access to one Commerce menu item, `RetailPurchTableListPage`, that opens the same form. If Commerce is used, test whether view-only users can edit orders from there.

Approval in workflow also needs the workflow to assign the item to that person. Posting without approval depends on whether workflow is required for that document.
