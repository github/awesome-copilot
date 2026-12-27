# Standard roles that combine sensitive duties

Read from the shipped metadata of application builds 10.0.2790.83 and 10.0.2790.105. Use this to say where the risk most likely is, then confirm it in the target version and environment.

**A role that is not listed here was not checked. That does not mean it is clean.**

| Standard role | Can do | Conflict to raise |
|---|---|---|
| Accounts payable manager (`VendInvoiceAccountsPayableManager`) | Maintain vendors and their bank accounts, enter vendor invoices, approve vendor invoices, approve vendor payments | One person can change a vendor, enter and approve its invoice, and approve the payment |
| Accounting supervisor (`LedgerAccountingSupervisor`) | Enter and post general journals, approve general journals | Enters and approves the same journal |
| Accounting manager (`LedgerAccountingManager`) | Maintain vendors and their bank accounts, approve vendor invoices, approve general journals | Changes a vendor and approves its invoice |
| Purchasing agent (`VendPurchasingAgent`) | Maintain vendors and their bank accounts, change purchase orders, act on purchase order approvals | Creates a vendor, orders from it, and can approve if workflow assigns it |
| Buying agent (`TradeBuyingAgent`) | Change purchase orders, act on purchase order approvals | Changes and approves the same order, if workflow assigns it |
| Purchasing manager (`TradePurchasingManager`) | Maintain vendors and their bank accounts, approve purchase orders with read-only access to them | Changes a vendor and approves orders to it |

These preparing roles hold the entry duty and **not** the matching approval duty. That is narrower than "cannot approve", so read the last column:

| Standard role | Can do | Does not hold | Still check |
|---|---|---|---|
| Accounts payable clerk (`VendInvoiceAccountsPayableClerk`) | Enter, submit and post vendor invoices | `VendInvoiceVendorInvoiceApprove` | Can use the **Invoice approval** journal, through the privilege `LedgerJournalTable4Maintain` assigned directly to the role |
| Accounts payable payments clerk (`PaymAccountsPayablePaymentsClerk`) | Prepare, generate and post vendor payments | `PaymVendorPaymentTransactionsApprove` | No vendor payment approval found elsewhere in the role |
| Accountant (`LedgerAccountant`) | Enter, submit and post general journals | `LedgerLedgerTransactionsApprove` | No general journal approval found elsewhere in the role. It does hold workflow approval for bank reconciliations and fixed assets |

The Accounts payable manager does **not** hold the payment preparation duty, `PaymVendorPaymentsMaintain`. The Accounting manager does **not** hold the journal entry duty, `LedgerJournalsAndTransactionsMaintain`.

## Duties behind the table

| Duty | What it grants here |
|---|---|
| `VendVendorMasterMaintain` | Maintain vendors, including `VendBankAccountsMaintain` for bank accounts |
| `VendInvoiceVendorInvoicesMaintain` | Enter, submit and post vendor invoices |
| `VendInvoiceVendorInvoiceApprove` | Approve vendor invoices in workflow |
| `PaymVendorPaymentsMaintain` | Prepare, generate and post vendor payments |
| `PaymVendorPaymentTransactionsApprove` | Approve vendor payments in workflow |
| `LedgerJournalsAndTransactionsMaintain` | Enter, submit and post general journals |
| `LedgerLedgerTransactionsApprove` | Approve general journals in workflow |
| `PurchOrderMaintain` | Change purchase orders, and approve them in workflow |
| `PurchOrderApprove` | Approve purchase orders, read-only otherwise |

Only these nine duties were compared across all nine roles. The three preparing roles were also searched in full for the approval actions of the matching duty. A role can get the same access through another duty or a privilege assigned directly, so open the whole role before signing it off.

Approval in workflow also needs the workflow to assign the item to that person. Posting without approval depends on whether workflow is required for that document.
