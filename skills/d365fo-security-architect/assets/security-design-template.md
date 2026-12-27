# Security design: <change or process>

| | |
|---|---|
| Application version | |
| Facts read from | Security configuration / metadata / both / reference file for build <number> |
| Date checked | |
| Control owner | |
| Status | Draft / Approved |

## 1. Summary

<Two or three sentences: who gets what, what is separated, and what needs a decision.>

## 2. Personas

| ID | Persona | Person, integration or agent | Task: view, prepare, approve, administer | Legal entities | Current roles |
|---|---|---|---|---|---|
| P1 | | | | | |

## 3. Access changes

| ID | Persona | Entry point or object | Access today | Change | Access after | Why a smaller change does not work | Source |
|---|---|---|---|---|---|---|---|
| SEC-1 | P1 | | | | | | |

Mark anything not read from a source as `UNVERIFIED`.

## 4. Segregation of duties

| ID | Persona | Can do | Can also do | Where: one duty, one role, or combined roles | Decision: remove, rule, or accept | Owner |
|---|---|---|---|---|---|---|
| SOD-1 | | | | | | |

- **Rules to create or change, and date validated:** <first duty, second duty, date>
- **Disallow approval by submitter:** Yes / No, decided by <name>. If No, record self-approval under accepted risks, even if a final approver is used
- **Users who get roles through directory groups:** <none, or how they are checked>
- **Who reviews overridden conflicts, and how often:** <name, frequency>

### Accepted risks

| Risk | Reason accepted | Compensating control | Owner | Review date |
|---|---|---|---|---|
| | | | | |

## 5. Data, entities and integrations

| Entity or service | Integration mode | Used by | Create, read, update, delete | Sensitive fields | Record-level restriction needed |
|---|---|---|---|---|---|
| | | | | | |

## 6. Licence impact

| Persona | Licence today | Licence after | Confirmed by: report and date, or "to be confirmed" |
|---|---|---|---|
| P1 | | | |

## 7. Tests

Test in an environment whose security configuration matches production. Otherwise a "denied" result there says nothing about production.

Include at least one "denied" test for **every** `SEC` change and every `SOD` conflict you remove. Test the level just above what was granted, a person who should not have the access, or the access that was taken away. Repeat it for each way in: every menu item and data entity that reaches the same data.

For every `SOD` conflict handled by a **rule**, assign a sandbox user a role from each side, or the one role that holds both duties, and confirm that the conflict is reported. A clean validation result can also mean that the rule names a duty nobody holds.

Sign in as a user who holds the persona's **complete** set of roles, not only the new one. Otherwise another role can still grant what the test shows as denied. Test an integration or agent through the identity it really uses.

Pair each "denied" test with an "allowed" test on the same record and legal entity, by a user who has the access. A refusal counts only if the allowed test works and the missing permission is the reason. Legal-entity limits, record-level policies and workflow assignment can also refuse someone.

| ID | Persona | Roles held | Try to | Expected | Covers |
|---|---|---|---|---|---|
| T1 | | | | Allowed | SEC-1 |
| T2 | | | | **Denied** | SEC-1 |
| T3 | | | | **Denied** | SOD-1, removed |
| T4 | | | | Conflict reported | SOD-2, handled by a rule |

Do not run these tests as System administrator. That role has full access, so nothing would be denied.

## 8. Deployment and upkeep

- **Built in:** code or Security configuration
- **How it moves between environments:**
- **Copied roles and duties to review after each update:**

## 9. Assumptions and open items

| Item | Assumption or open | Owner | Needed by |
|---|---|---|---|
| <Only if Security configuration was not read> No changes to these roles were made there | Assumption | | |
