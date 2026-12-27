# Segregation of duties

## What the built-in rules do and do not cover

A segregation-of-duties rule names a **first duty** and a **second duty**, a severity, a risk and a mitigation. Design around these limits:

| Limit | Basis | What to do |
|---|---|---|
| A conflict **inside one duty** cannot be written as a rule | Follows from the rule having two duty fields | Read the privileges in every duty that touches approval, posting or payment |
| Privileges assigned **directly to a role** are not named by any rule | Follows from the same rule structure | Move them into a duty, then create or update a rule that pairs **that duty** with the conflicting one, and validate it. Moving them is not enough on its own. For protected sensitive fields, see `data-access.md` |
| Creating a rule does **not** check existing roles or users. Later changes to roles and assignments are checked | Documented | Run **Validate duties and roles** for each rule, then **Verify compliance of user-role assignments** |
| Validation runs **only for the selected rule** | Documented | Validate every rule after adding or changing one |
| Users who get roles through **Active Directory groups** are not verified | Documented | Check those users separately, and state it as a control gap |
| An administrator can **allow** a conflicting assignment by entering a reason | Documented | Decide who reviews overrides, and how often |
| A rule does not stop a user **approving their own submission** | Documented as a separate workflow setting | See below |

## Self-approval

By default, a person who submits a document to workflow can approve it if the approval step is assigned to them. To prevent this, set **Disallow approval by submitter** to **Yes** under **System administration > Workflow > Workflow parameters > General > Approver**.

- Record an explicit decision for this setting. Do not assume it is on.
- **If it is Yes** and a step uses a final approver, choose someone who does not normally submit those documents, because they cannot approve their own.
- **If it is No,** a final approver is not a self-approval control. It adds another approval when the submitter also approves, but nothing stops a final approver who submitted the document from approving it. Record that as a risk.
- This setting covers the **submitter**. It does not establish that the approver never edited the document. If that matters, test it.

Workflow and security do different jobs. The workflow configuration decides **who receives** the approval. Security decides **whether they can act** on it. Check both.

## Worked example: a standard duty that can change and approve

Read from the shipped metadata of application builds 10.0.2790.83 and 10.0.2790.105. Check it again in the version you are designing for.

| Duty | Contains | Meaning |
|---|---|---|
| `PurchOrderMaintain` | `PurchTableDetailsMaintain` | Create, change and delete purchase orders |
| `PurchOrderMaintain` | `PurchTableApprovalApproveProcess`, `PurchLineApprovalApproveProcess` | Approve, reject and delegate in purchase order workflows |
| `PurchOrderApprove` | The same two approval privileges, with `PurchTableDetailsView` | Approve, with read-only access to the main order pages. See the Commerce exception in `standard-roles.md` |

`PurchOrderMaintain` looks like the "prepare" half of the pair, but it holds both halves. It is assigned to standard roles including `TradeBuyingAgent` and `VendPurchasingAgent`.

**A rule between `PurchOrderMaintain` and `PurchOrderApprove` does not solve this.** A buyer who holds only `PurchOrderMaintain` never triggers it.

The privilege alone does not let a buyer approve any order they like, because workflow must also assign the approval to them. The risk is that workflow configuration becomes the only control.

If the business needs a real separation:

1. Copy `PurchOrderMaintain` and remove the approval privileges from the copy, at header and line level.
2. Give buyers a copied role that uses the reduced duty, **in place of** the old one. Remove or replace every other role they hold that still grants `PurchOrderMaintain`, then check their combined access. If **Assign users to roles** has a rule that assigns the old role automatically, change the rule or exclude those users, or the role comes back. Check directory groups too.
3. Give approvers `PurchOrderApprove`. If Commerce is used, test whether they can still edit orders from the Commerce purchase orders page, described in `standard-roles.md`. If they can, the access comes from inside the privilege `PurchTableDetailsView`, so reducing the duty alone does not remove it. Copy the privilege without that menu item, and use the copy in place of the original in **every** duty the approver holds that contains it, through copied duties. In the standard Purchasing manager role, those are `PurchOrderApprove` and `PurchOrderToInvoiceProgressInquire`. Then check that approvers can still open and approve orders. If you do not do this, record it as an accepted risk.
4. Create a rule between the **reduced duty** and `PurchOrderApprove`, then validate it. If step 3 gave approvers a copied approval duty, add the same rule for the copy, because a rule on the original does not see it. Consider a second rule between the **reduced duty** and the original `PurchOrderMaintain`, to flag a buyer who gets the original back through another role. Then list every other role that still contains `PurchOrderMaintain`. No rule can catch someone who holds only that duty, so remove it from those roles or record the risk.
5. Set **Disallow approval by submitter** to **Yes**.
6. Confirm that approval is required at all. Without change management, a purchase order is **Approved** as soon as it is created. Check **Activate change management** in **Procurement and sourcing parameters**, and whether it applies to all vendors and can be overridden on an order. Firmed planned orders are approved automatically whatever this setting is, so decide who may firm them.
7. Test it in a sandbox workflow, with orders **submitted by someone else**. Otherwise step 5 can block the buyer and hide a permission that is still there.
   - First confirm that a person with `PurchOrderApprove` can be assigned an order and approve it.
   - Then change only the approver, to a buyer. The buyer must not be able to approve. If workflow refuses to assign the work item, it is a pass only if the first test worked and the error shows that the missing permission is the reason.
   - Create an order as a buyer and try to confirm it without approval. It must be blocked. If change management can be overridden on an order, repeat this after trying to turn it off as the buyer.

Otherwise, record it as an accepted risk with an owner and a compensating control.

**Check receiving as well.** `TradeBuyingAgent` also holds `PurchPackingSlipMaintain`, which posts product receipts. One person can then change an order, approve it if workflow assigns it, and record the goods as received. These are separate duties, so a rule between the ordering duty and `PurchPackingSlipMaintain` does detect it. If you use the reduced duty, name that one in a rule as well as the original, and add a second rule between `PurchOrderApprove` and `PurchPackingSlipMaintain`, because the reduced duty no longer covers approval. If approvers hold a copied approval duty, add that rule for the copy too.

## Worked example: conflicts in both the approving and the preparing role

Same builds. The main conflict is in the approving role, but the preparing role is not clean either.

| Role | Duties | Meaning |
|---|---|---|
| `VendInvoiceAccountsPayableClerk` | `VendInvoiceVendorInvoicesMaintain`, plus the privilege `LedgerJournalTable4Maintain` assigned directly to the role | Enter, submit and post vendor invoices, and use the **Invoice approval** journal. No approval in vendor invoice workflow |
| `VendInvoiceAccountsPayableManager` | `VendInvoiceVendorInvoicesMaintain` **and** `VendInvoiceVendorInvoiceApprove` | Enter **and** approve. Invoice duties only: the role also maintains vendors and approves payments, see `standard-roles.md` |

**The manager.** Unlike the purchase order example, a rule between these two duties does detect this one, because they are separate duties in one role. Expect the rule to flag the standard manager role, and decide whether to copy and reduce it or accept the risk.

**The clerk.** The same rule does not flag the clerk, because the journal access comes from a privilege assigned directly to the role. If the business uses invoice register and invoice approval journals, decide whether clerks should have it. If not, remove it from a copied role. If so, move it into a duty and pair that duty in a rule.

## Pairs to check first

These are starting points, not a complete control matrix. The customer's control owner decides which apply. Find the actual duties and privileges in the target version.

| First activity | Second activity | Risk |
|---|---|---|
| Maintain vendors or vendor bank accounts | Generate or approve vendor payments | Payment to a false or changed account |
| Create or change purchase orders | Approve purchase orders | Unapproved spend |
| Approve purchase orders | Record product receipts | Paying for goods that never arrived |
| Enter vendor invoices | Approve vendor invoices | False or duplicate invoice paid |
| Enter journals | Approve or post journals | Unreviewed postings |
| Maintain customer credit limits | Release sales orders | Credit control bypassed |
| Change approval limits or workflow | Approve under them | The control is changed, then passed |
| Assign security roles | Perform business transactions | Access granted to oneself |

## Sources

- [Set up segregation of duties](https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/sysadmin/set-up-segregation-duties)
- [Identify and resolve conflicts](https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/sysadmin/identify-resolve-conflicts-segregation-duties)
- [Assign users to security roles](https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/sysadmin/assign-users-security-roles)
- [Approve and confirm purchase orders](https://learn.microsoft.com/dynamics365/supply-chain/procurement/purchase-order-approval-confirmation)
- [Prevent the submitter from approving](https://learn.microsoft.com/dynamics365/fin-ops-core/fin-ops/organization-administration/configure-approval-process-workflow#prevent-the-submitter-from-approving-steps-in-the-workflow)
