# Backend Overview

`rhosocial-activerecord-sqlserver` is the Microsoft SQL Server backend for
[rhosocial-activerecord](https://github.com/rhosocial/python-activerecord). It
binds the framework's ActiveRecord models and query builder to SQL Server's
dialect and to the `pyodbc` driver. It cannot be used standalone — it is an
add-on to the core library.

The backend speaks SQL Server on its own terms instead of flattening it to a
lowest-common-denominator SQL: DML that returns affected rows uses `OUTPUT`,
temporal queries use `FOR SYSTEM_TIME`, schema objects are named with
`[...]`-quoted identifiers, and server-specific features (SQL Graph,
memory-optimized tables, columnstore, partitioning) appear only on the versions
that support them. You keep a single API and can still preview the exact T-SQL
through `.to_sql()` before anything runs.

> 💡 *AI prompt: "What does it mean that this backend renders native T-SQL rather than portable SQL? How can I see the statement before it is executed?"*

## Design principles

1. **Backend implementation** — extends the core Expression–Dialect–Backend
   layering with SQL Server-specific dialect, expressions, types, adapters and
   mixins. Query structure is built as expression nodes; the dialect renders
   them to T-SQL only when `.to_sql()` is called.
2. **Driver** — uses `pyodbc` for connectivity. Async support is provided by
   `aioodbc` through `AsyncSQLServerBackend`, with the same method names as the
   sync backend (add `await`).
3. **Namespace package** — installs under
   `rhosocial.activerecord.backend.impl.sqlserver` as part of the core library's
   PEP 420 namespace.
4. **Capability negotiation** — a broad set of `supports_*` switches, many of
   them version-gated against the connected server, decide whether a feature
   can be rendered. See [Capability gates](../capabilities/README.md).

## Quick links

- **[Relationship with the Core Library](relationship.md)**: which side owns
  which concern, and how the pieces fit together
- **[Supported Versions](supported_versions.md)**: SQL Server, Python, driver and
  core-library versions

> ⚠️ **Development stage**: this package is under active development. APIs may
> change and some features are not yet production-ready.

## Where to go next

- [Installation and configuration](../installation/installation.md)
- [Quick start with a declarative model](../getting_started/quick_start.md)
- [SQL Server-specific field types](../modeling/field_types.md)
- [Database introspection](../introspection/README.md)
