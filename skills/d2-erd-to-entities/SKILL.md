---
name: 'd2-erd-to-entities'
description: 'Convert a D2 (.d2) database/ER diagram into C# Entity Framework Core entities and create them in the project. Use when the user supplies a D2 ERD (sql_table shapes) and wants EF Core entity classes, configurations, DbContext updates, or migrations generated from it. Inverse of efcore-d2-db-diagram.'
---

# D2 ERD → Code Entities

Read a `.d2` diagram and generate code. D2 is plain text, so no decoding is needed.

## Inputs

- Project folder, namespace, and EF Core conventions — inspect `*.csproj`, `DbContext`, `Entities/`, and `Domain/`.
- Mapping style: `IEntityTypeConfiguration<T>` (default) or data annotations.
- The project must be C# with Entity Framework Core. If no EF Core project is found, stop and report that this skill cannot generate code for the target project.

## Workflow

1. **Read the `.d2`.** Run `d2 fmt` if the CLI exists to normalize it. Resolve `...@import` files if present.
2. **Parse tables:** shapes with `shape: sql_table` (or `shape: class`). The shape key is the table name; nested containers (`schema.table`, groups) become schema/bounded-context hints.
   - Column line: `name: type {constraint: primary_key}` or `{constraint: [primary_key; foreign_key; unique]}`. Types like `varchar(100)`, `uuid`, `int`. Nullability: `NOT NULL` in the type text, a `?` suffix, or a `nullable`/`required` marker if the diagram uses one; otherwise treat nullability as unknown and ask before choosing nullable or required output.
   - Quoted keys (`"Order Items"`) and `\n` in labels: normalize.
3. **Parse relationships:** connections like `orders.customer_id -> customers.id`. The arrowhead/label carry cardinality: `source-arrowhead`/`target-arrowhead` with `shape: cf-one`, `cf-one-required`, `cf-many`, `cf-many-required`, or labels such as `1:N`, `N:M`. The `->` source column is typically the FK (dependent side); a connection at table level (no column) is insufficient to generate a safe FK mapping, so stop and ask for the dependent FK column (including composite mappings) before generating code. Handle `<-`, `<->`, `--`.
4. **Build and show the intermediate model** (entities, columns, keys, relationships) and list assumptions.
5. **Defaults (report each used):** no PK → preserve the entity as keyless/unknown and ask before inventing a key; type mapping `int`→`int`, `bigint`→`long`, `varchar/text`→`string`, `bool`→`bool`, `timestamp/datetime`→`DateTime`/`DateTimeOffset` per project, `decimal(p,s)`→`decimal`, `uuid`→`Guid`, `date`→`DateOnly`; join table with only two FKs → explicit join entity unless user prefers skip navigations; snake_case/plural tables → singular PascalCase classes, preserving originals via `ToTable`/`HasColumnName`.
6. **Generate** (follow `ef-core` and `dotnet-best-practices` skills): entity class per table with scalars, FKs, navigations, initialized collections; one `IEntityTypeConfiguration<T>` each (table, key, required, max length, precision, indexes/unique, `HasOne/WithMany/HasForeignKey/OnDelete`); add `DbSet<T>`; use `ApplyConfigurationsFromAssembly`. Never overwrite existing entities silently — merge or ask.
7. **Verify** with `dotnet build`; propose (don't run unprompted) `dotnet ef migrations add <Name>`.
8. **Report** files changed, parsed model, assumptions, unparsed D2 constructs.

## Rules
- Diagram is the source of truth; never invent columns, label guesses.
- Round-trip check: if `efcore-d2-db-diagram` produced the file, its conventions (join tables, owned types as nested/inline tables, enum notes) apply — preserve owned cardinality: singular owned types use `OwnsOne`, collection/many owned types use `OwnsMany`, and do not generate them as separate regular entities.
- Ignore styling keys (`style`, `direction`, `near`, `classes`, `vars`).
- Delete temporary scripts unless the user wants them kept.
