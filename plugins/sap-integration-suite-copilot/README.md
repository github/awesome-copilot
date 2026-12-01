# SAP Integration Suite Copilot

An SAP Cloud Integration (CPI) agent for GitHub Copilot, packaged with the `sap-cloud-integration` skill so the agent and the CPI runtime knowledge it relies on install together.

## What's in the plugin

### Custom agent

| Agent | What it does |
|---|---|
| `@SAP Integration Suite Copilot` | Designs, builds, reviews and troubleshoots SAP BTP Integration Suite work: CPI iFlows, Groovy, XSLT/message mapping, adapters, API Management, Event Mesh, B2B/EDI, MCP and API-to-AI integrations. Includes **Review this design** and **Generate test cases** handoffs. |

### Skill

| Skill | What it does |
|---|---|
| `sap-cloud-integration` | CPI runtime behavior that general models often get wrong: Groovy script API, header and property scope across JMS and ProcessDirect, Exception Subprocess status, JMS retry and idempotency, and an MPL-error-to-root-cause map for SFTP, HTTP/OAuth, IDoc, OData, SOAP, AS2 and Cloud Connector. |

## Example prompts

- "My Exception Subprocess ends with an End event and failed messages show as Completed. Why?"
- "iFlow A sets a property, then calls iFlow B over JMS, and the property is empty in B. Fix it."
- "Write a Groovy script that logs the payload to the MPL safely."
- "IDoc from CPI to S/4HANA arrives with status 56."

## Notes

- Answers are static analysis unless you confirm a successful tenant test; the agent says so in each answer.
- Covers SAP Cloud Integration on the Cloud Foundry environment. Not for SAP PI/PO or ABAP development.
- Not affiliated with or endorsed by SAP.
