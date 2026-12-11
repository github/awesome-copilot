---
name: noderings
description: Search, order and manage VPS servers and DNS records on the NodeRings marketplace. Use when the user wants to compare VPS plans by location, price or size, create or power a server, or edit DNS records.
---

# NodeRings

NodeRings is a marketplace for VPS providers. Providers list plans and set their own prices; buyers order and manage servers from one console or API.

## Connect

- Hosted MCP server: https://mcp.noderings.com/mcp (Streamable HTTP, OAuth; the token is scoped to one organization). Add it as a remote MCP server in your client and sign in when asked.
- Public price list, no sign-in: https://noderings.com/pricing.json (one entry per plan per location). Use it to answer price questions when the MCP server is not connected.
- API docs: https://docs.noderings.com
- MCP server source: https://github.com/noderings/mcp

## Useful tools

- Plans: `list_marketplace_offerings`, `get_marketplace_plan`
- Servers: `list_virtual_machines`, `get_virtual_machine`, `create_virtual_machine`, `update_virtual_machine_power`
- SSH keys: `list_ssh_keys`
- DNS: `list_dns_zones`, `list_dns_records`, `upsert_dns_record`

## Rules

1. Look up plans first (`list_marketplace_offerings`), then create the server with a `plan_id` from that list.
2. Create a server only with SSH key ids from `list_ssh_keys`. Never ask for or paste a private key.
3. Ask the user before creating, stopping or deleting anything that costs money or removes data.
4. There is no shell access over MCP. Tell the user to connect with SSH from their own machine.

Maintained by the NodeRings team.
