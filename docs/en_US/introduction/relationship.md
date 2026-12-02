# Relationship with the Core Library

The core library owns the ActiveRecord abstraction: declaring a `Model`, its
fields and mixins, defining relations, building queries and expressions, and
the introspection/partition *contracts*. This backend owns the SQL Server side
of those contracts:

| Concern | Core library | This backend |
|---------|--------------|--------------|
| Model declaration, fields, mixins, relations | ✅ | — (reused as-is) |
| Query builder and expression nodes | ✅ | SQL Server expression subclasses and dialect rendering |
| Native type mapping | core type classes | `SQLServer*Type` variants (e.g. `SQLServerNVarCharType`) and adapters |
| Connection configuration | `ConnectionConfig` base | `SQLServerConnectionConfig` (ODBC string, auth, encryption) |
| CRUD / DDL / DML execution | backend protocol | `SQLServerBackend` / `AsyncSQLServerBackend` |
| Introspection contract and result types | ✅ | catalogue queries against `sys.*` / `INFORMATION_SCHEMA`, capability answers |
| Partitioning contract, plan and suggestions | ✅ | `SQLServerPartitionPlan`, partition expressions, eight `suggest_partition_*` methods |
| Transactions | `TransactionManager` | `SQLServerTransactionManager` (SNAPSHOT, savepoints) |

A declarative model is written once against core's `ActiveRecord` API and then
bound to this backend. See [Quick start](../getting_started/quick_start.md) and
the [runnable examples](../../examples/README.md).
