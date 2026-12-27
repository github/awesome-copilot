# Data entities, integrations and record-level access

## Data entities are entry points of their own

A data entity has two entry points, and each can be secured separately.

| Integration mode | Covers |
|---|---|
| Data services | OData, including Excel editing |
| Data management | File import and export, and connector integration |
| All | Both |

Avoid **All** unless both are needed. It is simpler, but someone given access for one purpose also gets the other route.

| Purpose | Privileges Microsoft recommends creating | Put them in |
|---|---|---|
| File import and export | `<Entity>Import`, `<Entity>Export`, mode Data management | The data management duties for that entity category |
| Integration through OData | `<Entity>View`, `<Entity>Maintain`, mode Data services | New duties made for the integration |
| Excel editing by page users | `<Entity>View`, `<Entity>Maintain`, mode Data services | The duties that already grant the page |

Creating both privileges does not mean giving everyone both. Assign them by need:

- **Only reads:** `<Entity>View`. This includes Excel users who have read-only access to the page.
- **Only adds or updates:** a separate privilege limited to that access level. `<Entity>Maintain` normally grants **Delete**, which includes create and update.
- **Also deletes:** `<Entity>Maintain`.

## Record-level restrictions (XDS)

Roles grant access. Extensible data security (XDS) policies take rows away. Try legal-entity restrictions on role assignments first, and use XDS only when those cannot meet the requirement.

Check these before you propose a policy:

- **Data entities.** Microsoft's data entity security page says data entities do not support XDS concepts. Other Microsoft guidance uses XDS to protect data that is reached through virtual entities. Do not assume either way: list every entity that exposes the restricted table, and test it as the restricted user.
- **Financial dimensions.** XDS is not supported on financial dimension data, and Microsoft warns that it corrupts that data. A policy on a backing table such as customers or vendors can also make dimension values appear blank.
- **Several policies combine as an intersection.** A record must satisfy all of them. A second role with its own policy can therefore show the user *fewer* records.
- **Performance.** The policy query is added to reads and writes on the constrained tables. Test with production-like volumes.
- **Bypass role.** `XDSDataAccessPolicyBypassRole` switches the policies off for a user. It helps with diagnosis. Include it in access reviews, and remove it afterwards.

## Sensitive fields

Some tables and fields need an explicit grant because of the Table Permissions Framework (the `AOSAuthorization` property). This also applies through data entities. If an entity contains a field such as a bank account number that is not essential to its purpose, grant that field through a separate privilege so it is easy to see who has it.

## Integrations and AI agents

Treat every integration, app or agent as a persona with its own identity and custom role. Do not share an identity between integrations, and do not reuse a person's role.

For each one, record:

1. **Reads:** which entities, and in which legal entities
2. **Writes:** which entities, and whether it creates, updates or deletes
3. **Must never do:** approve, post, pay, change bank details, change limits, or administer security, unless each is explicitly accepted
4. **Who approves its work:** a named role held by people

Prefer letting an integration or agent **propose** a change that a person approves in their own session. If it changes the record itself, the audit trail shows the integration identity, not the person who decided.

An instruction in a prompt is not an access control. If an agent must not change purchase orders, its role must not allow it.

## Sources

- [Security and data entities](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/security-data-entities)
- [Extensible data security policies](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/extensible-data-security-policies)
- [Power Pages with virtual entities](https://learn.microsoft.com/dynamics365/guidance/reference-architectures/finance-operations-dataverse-power-pages#virtual-entities-for-finance-and-operations-apps)
