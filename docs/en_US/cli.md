# Command Line: Inspecting Dialect Support

The SQL Server backend ships a CLI for answering, without writing code, what this
dialect answers and where it differs from the shared vocabulary — and, once connected,
what the server's own catalogue and configuration actually hold.

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver --help
```

Subcommands: `info`, `query`, `introspect`, `status`, `partition`,
`named-expression`, `named-procedure`, `named-procedure-graph`,
`named-connection`, `named-migration`.

The `partition` group covers partition maintenance, including the CREATE-time
partition clause and the DROP TABLE plan; its verbs and exit codes are in
[CLI usage](cli/README.md#partition).

## `info`: no database needed

`info` builds the dialect class and connects to nothing:

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver info
python -m rhosocial.activerecord.backend.impl.sqlserver info -v
python -m rhosocial.activerecord.backend.impl.sqlserver info -vv
python -m rhosocial.activerecord.backend.impl.sqlserver info -o json
```

Without `--database` or `--named-connection` it answers for the dialect class at
version **16.0.0** (SQL Server 2022); `--version` simulates another release. This is
the entry point for "what does the framework believe this engine can do". It answers
the **capability surface**, not "what the server currently has".

### Reading the output

The command ends with a section like this:

```text
Capability Groups (support degree):
  93 groups (47 generic, 46 specific); 947 members:
  479 reuse, 243 override, 225 proprietary; 468 answers differ from the shared vocabulary

  Shared vocabulary (generic layer)
    array                                 3 members  (3 reuse)  yes=0 no=3
    cte                                   2 members  (2 reuse)  yes=0 no=0
    ...
  This backend's own vocabulary (specific layer)
    types                                62 members  (62 proprietary)  yes=31 no=0
    partition                            36 members  (8 override, 28 proprietary)  yes=11 no=9
    dialect                              19 members  (16 override, 3 proprietary)  yes=1 no=0
    ...
```

The four counts are **provenance**, not switch values:

| Word | Means |
|------|-------|
| `reuse` | generic's implementation is in force |
| `override` | this backend replaced generic's |
| `proprietary` | vocabulary generic never declared — this engine's own |
| `absent` | nothing declares it |

Switches get their own tally, `yes=… no=…`. An `unresolved=…` entry means that probe
raised — usually an insufficient server version or a missing compile-time extension,
and **not** a refusal. In this backend's offline run every switch resolves, at both
16.0.0 and 12.0.0, so no group carries an `unresolved` count; the field exists because
a probe can consult the server, and its reason is what the `-vv` view prints.

`-v` appends the difference list: which `generic:` groups this backend has rewritten,
member by member, and which `<backend>:` groups are its own vocabulary entirely:

```text
  Differences from the shared vocabulary:
  sqlserver:alter_table_modifier (10)
      format_add_column_action
      format_add_masked_action
      ...
```

### `-vv`: the diagnostic view

`-vv` adds a line per member with the **answer, the provenance, and the class whose
declaration is in force**:

```text
    explain                              14 members  (14 override)  yes=3 no=10
        format_explain_statement                 -            override   <- SQLServerExplainMixin
        supports_explain_analyze                 True         override   <- SQLServerExplainMixin
    dialect                              19 members  (16 override, 3 proprietary)  yes=1 no=0
        format_inline_index                      -            proprietary <- SQLServerDialect
        supports_database_assigned_integer_column True         proprietary <- SQLServerDialect
```

The column after `<-` is the one worth reading:

- provider is a **domain mixin** → normal; the answer belongs to the domain it is about.
  `explain` answers through `SQLServerExplainMixin`.
- provider is the **dialect class itself** → the answer was written in the composition
  skeleton, which is not a capability domain.
- a switch shows `unresolved(…)` → it depends on the server, and must not be read as a
  refusal.

`dialect` is the group that shows the second shape, and its size is deliberate: it holds
**19 members** — 18 statement formatters and one switch (`supports_database_assigned_integer_column`) —
because the type answers were moved out into `types` (**62 members**) and the partition
answers into `partition` (**36 members**), each with its own domain mixin. What remains
on the class is statement adapters, not a capability domain; a 19-member `dialect` group
is small by design, not a missing surface.

### `-o json`

The same structure appears under the `capability_surface` key: `totals`, `groups`,
`differences`, plus `target` and `dialect_class` naming what was described. Per-member
detail is **not** carried by default — it repeats a fully-qualified class name per member
and dominates the payload — and is present only at `-vv`.

## `rich` is optional

With it installed the same command renders a table; without it, JSON. Both are correct
outcomes rather than a degradation:

```bash
pip install rich          # if you want the table
```

When calling the CLI from a script, do not depend on the format — ask with `-o json`.

A note for anyone running this repository's tests: the CLI suite is split by whether
`rich` is installed. In the no-rich environment the offline CLI tests run (measured:
378 passed, 11 skipped); with `rich` installed the no-rich assertions are skipped
instead (3 passed, 386 skipped). An earlier revision of that suite failed those
assertions outright when `rich` was present. That is a fact about the test suite, not
about the CLI's behaviour.

## After connecting: `status` and `introspect`

`info` reports what the **dialect class** answers. To learn what **this server** does,
connect first. `info` also accepts the connection flags: give it `--database` or
`--named-connection` and it connects and adapts before printing, so the surface it shows
is the server's, not the class's default.

### `status`: the server's live configuration and state

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver status config \
  --host 127.0.0.1 --port 1433 --user sa --password secret --database app
```

The optional type is one of `all` (default), `config`, `performance`, `connections`,
`storage`, `databases`, `users`; `-o` accepts `table`, `json`, `csv` or `tsv`. Without
`--database` (or a named connection) the command refuses before connecting:

```text
Error: --database is required for status
```

Live values — version, configuration entries, status counters — complement `info`'s
static answers.

### `introspect`: the catalogue

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver introspect schemas --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect tables --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect columns orders --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect partitions orders --database app -o json
python -m rhosocial.activerecord.backend.impl.sqlserver introspect runtime --database app -o json
```

This reads the catalogue: which schemas, tables, columns, indexes, constraints, views,
procedures, functions, sequences, user-defined types and partitions really exist, plus
SQL Server's operational readings (`unused-indexes`, `index-stats`, `runtime`,
`dependencies`) and data profiles (`column-profiles`, `value-samples`, `join-coverage`).
Table-scoped types such as `columns`, `indexes` and `partitions` require a name;
`constraints`, `types`, `views`, `triggers` and `dependencies` accept an optional one;
the rest take none. It is a different question from the capability surface — the surface says
"which statements can I render", introspection says "what the database actually holds".
A family the server cannot answer is refused by its probe (exit **2**, "not supported by
this server") before a statement is sent; `table-stats` and `ddl` answer that way on
every release. Without `--database` the command exits **1** with
`Error: --database is required for introspection`.

### The version and the edition change the answers

After connecting, the backend runs `introspect_and_adapt()`, writing the server's real
version **and** its `SERVERPROPERTY('Edition')` label into the dialect. Only then do
`supports_*()` answers reflect **that server** rather than the class's defaults. So the
same backend:

- answers "what the class can do" in `info` at the version it was given (16.0.0 by
  default);
- may answer differently for the same question once connected and adapted.

Version floors, measured on the dialect class directly:

| `supports_*` | 12.0.0 (2014) | 13.0.0 (2016) | 14.0.0 (2017) |
|--------------|---------------|---------------|---------------|
| `supports_json_type()` | `False` | `True` | `True` |
| `supports_system_versioning()` | `False` | `True` | `True` |
| `supports_sql_graph()` | `False` | `False` | `True` |
| `supports_sequence()` | `True` | `True` | `True` |

Edition matters too, because several switches are Enterprise features:
`supports_table_partitioning()` (2008+) and `supports_concurrent_index()`
(`ONLINE = ON`) answer `True` while the edition is unknown, `False` on Standard / Express /
Web / Personal / Azure SQL Database, and `True` on Enterprise / Developer / Evaluation.
Measured for a 16.0.0 dialect: `True` / `True` with no edition, `False` / `False` with
`Standard Edition (64-bit)`, `True` / `True` with `Developer Edition (64-bit)`.

To decide whether a version- or edition-gated feature is usable, the order matters:
connect, adapt, then ask.

```bash
python -m rhosocial.activerecord.backend.impl.sqlserver status config --database app --user sa --password ...
python -m rhosocial.activerecord.backend.impl.sqlserver info --database app -vv
```

`info --database app` adapts before it prints, so its `-vv` view is the server's answer.
A probe that reads `unresolved(…)` offline usually becomes a definite yes or no once
connected.

## The same implementation, from code

The CLI and your code use one kernel:

```python
from rhosocial.activerecord.backend.dialect import describe_dialect
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect

surface = describe_dialect(SQLServerDialect())                               # summary
detailed = describe_dialect(SQLServerDialect(), include_member_detail=True)  # diagnostic
```

`describe_dialect` needs only the dialect class, never a connection — the same reason
`info` works offline.

## See also

- **[Capability gates](capabilities/README.md)** — version floors and Enterprise-edition gates
- **[Database introspection](introspection/README.md)** — families, CLI types and exit codes
- **[CLI usage](cli/README.md)** — connection flags and the other subcommands
- **[The Generic and Specific Layers](https://github.com/Rhosocial/python-activerecord/blob/main/docs/en_US/backend/capability-surface.md)** — groups,
  provenance states and composition strategies
