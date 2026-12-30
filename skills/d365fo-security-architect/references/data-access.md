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
| Excel editing by page users | `<Entity>View`, `<Entity>Maintain`, mode Data services | The duties that already grant the page, at the same level: `<Entity>View` in view duties, edit access only in edit duties |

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

Some tables and fields need an explicit grant because of the Table Permissions Framework, or TPF (the `AOSAuthorization` property). Microsoft's data entity page calls it the Table Protection Framework. This also applies through data entities. **If the field is not protected,** a separate privilege controls nothing, because the entity's own privileges already expose the field. Protect it, or leave it out of the entity. In application builds 10.0.2790.83 and 10.0.2790.105, the account number and IBAN are protected on both `VendBankAccount` and `BankAccountTable`.

**If the field is protected,** and is not essential to the entity's purpose, grant that field through a separate privilege so it is easy to see who has it. Microsoft recommends assigning that privilege **directly to the roles** that need it. Segregation-of-duties rules do not see direct assignments, so list those roles in the design and in access reviews.

If the field controls payment, such as a bank account number, and the privilege allows more than reading, also check each of those roles against the payment duties yourself. Record every conflict with an owner and a compensating control. If you want a rule to detect it, put the privilege in a duty of its own and pair that duty instead.

## Integrations and AI agents

Start from these defaults for every integration and agent:

- Grant only the entities it needs, at the lowest level that works.
- **No approval, posting or payment rights,** and no access to bank details, limits or security.
- It **proposes** and a person approves.
- Enforce this in security. An instruction in a prompt is not an access control.

Then find out whose access it uses, because the controls are different.

- **Its own identity.** Treat it as a persona with a dedicated identity and a custom role. Do not share the identity between integrations, and do not reuse a person's role. An app runs as the user that its client ID is mapped to in **System administration > Setup > Microsoft Entra applications**. Make that a dedicated user, not Admin, holding only the custom role.
- **The signed-in user's.** A custom role for the agent has no effect here. It can do whatever that user can do. To enforce a limit, give the agent its own identity, or remove that access from everyone who can run it. Otherwise, record the gap as an accepted risk with an owner.

For each one, record:

1. **Identity:** which user it really runs as, and that user's roles
2. **Reads:** which entities, and in which legal entities
3. **Writes:** which entities, and whether it creates, updates or deletes
4. **Must never do:** approve, post, pay, change bank details, change limits, or administer security, unless each is explicitly accepted
5. **Who approves its work:** a named role held by people

Prefer letting an integration or agent **propose** a change that a person approves in their own session. If it changes the record itself, the audit trail shows the integration identity, not the person who decided.

If an agent must not change purchase orders, the roles of the identity it runs as must not allow it.

## Sources

- [Security and data entities](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/security-data-entities)
- [Register an external application](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/data-entities/services-home-page)
- [Extensible data security policies](https://learn.microsoft.com/dynamics365/fin-ops-core/dev-itpro/sysadmin/extensible-data-security-policies)
- [Power Pages with virtual entities](https://learn.microsoft.com/dynamics365/guidance/reference-architectures/finance-operations-dataverse-power-pages#virtual-entities-for-finance-and-operations-apps)
