# Command-Line Interface

The backend installs the `rhosocial-activerecord-sqlserver` script and can also
be invoked as a module:

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver <command>
```

Commands are registered under `cli/`: `info`, `query`, `status`, and the large
`introspect` family, plus named-connection, named-query and named-procedure
helpers.

## Connection flags

Connection parameters can be flags or environment variables:

| Flag | Environment variable | Default |
|------|----------------------|---------|
| `--host` | `SQLSERVER_HOST` | `localhost` |
| `--port` | `SQLSERVER_PORT` | `1433` |
| `--database` | `SQLSERVER_DATABASE` | required for introspection |
| `--user` / `--username` | `SQLSERVER_USERNAME` | `sa` |
| `--password` | `SQLSERVER_PASSWORD` | empty |
| `--driver` | `SQLSERVER_DRIVER` | `ODBC Driver 18 for SQL Server` |

`--trusted-connection` switches to Windows authentication. `--ssl` selects
`auto`, `require`, `verify-ca`, `verify-full` or `disabled`;
`--encrypt` / `--no-encrypt` and
`--trust-server-certificate` / `--no-trust-server-certificate` override it.
A named connection profile (`--named-connection`) may stand in for `--database`.
`--async` runs the same command through `AsyncSQLServerBackend`.

## Partition

`partition` groups partition maintenance. The shared verbs are `status`,
`list`, `plan` and `apply`; SQL Server adds `function-create`,
`function-drop`, `function-list`, `scheme-create`, `scheme-drop`,
`scheme-list`, `next-used`, `table-list`, `range` and `boundary`.

```bash
# capability matrix, optionally with one table's live partitions
python -m rhosocial.activerecord.backend.impl.sqlserver partition status
python -m rhosocial.activerecord.backend.impl.sqlserver partition status --table orders

# the table-lifecycle pair: the CREATE-time clause and the DROP plan
python -m rhosocial.activerecord.backend.impl.sqlserver partition plan --table orders \
  --strategy RANGE --op build \
  --definition "function=pf_orders; scheme=ps_orders; filegroups=PRIMARY; data_type=DATE; boundaries=2026-02-01" \
  --key created_at
python -m rhosocial.activerecord.backend.impl.sqlserver partition plan --table orders --op table_drop
python -m rhosocial.activerecord.backend.impl.sqlserver partition apply --table orders --op table_drop --yes

# one maintenance intent
python -m rhosocial.activerecord.backend.impl.sqlserver partition plan --table orders --op add \
  --definition "function=pf_orders; scheme=ps_orders; filegroups=PRIMARY; boundaries=2026-04-01"
```

`--op` names the intent (`build`, `add`, `split`, `merge`, `drop`,
`retention`, `table_drop`, `remove_partitioning`, ...), never the SQL verb. A
`--definition` / `--target` / `--plan-field` argument is `NAME=VALUE` fields
separated by `;`; `boundaries` and `filegroups` take comma-separated lists.
There is no separate create-table operation: `build` is the partition clause of
CREATE TABLE, and the table itself is created with `query` or by your
application. `apply` runs the chain only with `--yes`.

Exit codes: **0** valued, **1** refused, **2** no action (argparse also exits 2
on a malformed command line), **3** structurally absent, **4** usage (for
example `apply` without `--yes`), **5** execution failed. When the engine has no
direct statement for an intent but the answer is still valued through an
equivalent mechanism -- SQL Server's `drop` is `MERGE RANGE` -- the output says
so. `build`, `retention` and `table_drop` have no capability probe of their own,
so their `direct_support` is `null` and no equivalent-support note is printed.

## Introspection

```bash
# Schema and tables
python -m rhosocial.activerecord.backend.impl.sqlserver introspect schemas --database mydb
python -m rhosocial.activerecord.backend.impl.sqlserver introspect tables --database mydb
python -m rhosocial.activerecord.backend.impl.sqlserver introspect columns orders --database mydb

# Operational readings and exact data profiles
python -m rhosocial.activerecord.backend.impl.sqlserver introspect unused-indexes --database mydb
python -m rhosocial.activerecord.backend.impl.sqlserver introspect runtime --database mydb
python -m rhosocial.activerecord.backend.impl.sqlserver introspect column-profiles orders --database mydb
```

Every introspect type is gated on its `supports_*` probe: a refused family exits
**2** with "not supported by this server" before a statement is sent. DDL
extraction is not offered at all because the probe is permanently `False`.
Output formats are `-o table` (default, rich), `json`, `csv` and `tsv`, with
`--rich-ascii` for plain table borders.

The complete list of introspection types, their name arguments and exit-code
rules is in [Database introspection](../introspection/README.md#command-line-introspection).

## Other commands

- `info` — connection and server information (name, version, collation, edition).
- `query` — run a statement and render results in the chosen output format.
- `status` — report the connected server's capabilities and settings.
- `named-connection`, `named-query`, `named-procedure` — manage and run saved
  definitions; see the `examples/cli` and `examples/named_*` scripts in the
  repository's `src/.../examples/` tree.

> 💡 *AI prompt: "Why does the CLI refuse a capability-gated family with exit code 2 rather than printing an empty table?"*
