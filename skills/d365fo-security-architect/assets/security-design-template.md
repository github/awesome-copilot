# Security design: <change or process>

| | |
|---|---|
| Application version | |
| Facts read from | Metadata / Security configuration / both |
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

- **Disallow approval by submitter:** Yes / No, decided by <name>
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

Include at least one "denied" test for each persona.

| ID | Sign in as | Try to | Expected | Covers |
|---|---|---|---|---|
| T1 | | | Allowed | SEC-1 |
| T2 | | | **Denied** | SOD-1 |

Do not run these tests as System administrator. That role has full access, so nothing would be denied.

## 8. Deployment and upkeep

- **Built in:** code or Security configuration
- **How it moves between environments:**
- **Copied roles and duties to review after each update:**

## 9. Assumptions and open items

| Item | Assumption or open | Owner | Needed by |
|---|---|---|---|
| No changes to these roles were made in Security configuration | Assumption | | |
