# Partitioning on SQL Server

SQL Server does not spell partitioning the way PostgreSQL or MySQL do. There
is no `PARTITION BY` clause and no `PARTITION OF`. A partitioned table is
three catalogue objects working together:

```
CREATE PARTITION FUNCTION pf_logs (DATE)
    AS RANGE RIGHT FOR VALUES ('2026-01-01', '2026-02-01');

CREATE PARTITION SCHEME ps_logs
    AS PARTITION pf_logs ALL TO ([PRIMARY]);

CREATE TABLE dbo.logs (
    id INT NOT NULL,
    created_at DATE NOT NULL,
    CONSTRAINT pk_logs PRIMARY KEY (id, created_at)
) ON [ps_logs] ([created_at]);
```

- The **function** fixes the boundary values. `N` boundaries describe
  `N + 1` partitions, and `RANGE RIGHT` (the default) puts the boundary value
  in the partition to its right.
- The **scheme** maps each partition to a filegroup. `ALL TO` uses one
  filegroup; an explicit list needs one name per partition.
- The table is built `ON <scheme> (<column>)`. The partitioning column must
  be part of every unique index on the table, which is why the primary key
  above includes `created_at`.

## One partitioning column

A partition function takes **exactly one** column:
`CREATE PARTITION FUNCTION ... (<a>, <b>)` is a server error, and so is a
table `ON <scheme> (<a>, <b>)`. MySQL (multi-column KEY) and Oracle
(reference partitioning) do not share this limit, so a composite key is
not a spelling question: `suggest_partition_build` refuses it with
`operations is False` and a reason that names the single-column rule, and
its `keys` property report is marked unhonoured. A single key still returns
the full three-tier chain, including the `ON` clause.

## No subpartitions

SQL Server has no subpartitioning at any version. `supports_subpartitioning()`
returns `False`, and `SQLServerPartitionPlan` refuses a plan that asks for
another strategy or a `subpartition_by` at construction:

```python
from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

SQLServerPartitionPlan(
    function="pf_logs",
    data_type="DATE",
    boundaries=(date(2026, 1, 1),),
    subpartition_by="HASH",
)  # raises UnsupportedFeatureError
```

There is also no `ADD PARTITION` / `DROP PARTITION`: adding a partition means
`SPLIT RANGE`, and removing one means `MERGE RANGE`. `supports_add_partition()`
and `supports_drop_partition()` stay `False`; the SQL Server-specific
capability flags are `supports_split_partition()`, `supports_merge_partition()`
and `supports_exchange_partition()` (SQL Server spells it `SWITCH PARTITION`).

## DDL expressions

Each statement is an expression node; the dialect renders the text.

```python
from datetime import date

from rhosocial.activerecord.backend.impl.sqlserver.expression.query_parts.partition import (
    SQLServerDropPartitionFunctionExpression,
    SQLServerDropPartitionSchemeExpression,
    SQLServerPartitionFunctionExpression,
    SQLServerPartitionFunctionMergeExpression,
    SQLServerPartitionFunctionSplitExpression,
    SQLServerPartitionSchemeExpression,
    SQLServerPartitionSchemeNextUsedExpression,
    SQLServerSwitchPartitionExpression,
)

SQLServerPartitionFunctionExpression(
    dialect, "pf_logs", "DATE", [date(2026, 1, 1), date(2026, 2, 1)]
).to_sql()
# CREATE PARTITION FUNCTION [pf_logs] (DATE)
#   AS RANGE RIGHT FOR VALUES ('2026-01-01', '2026-02-01')

SQLServerPartitionSchemeExpression(
    dialect, "ps_logs", "pf_logs", [], all_filegroup="PRIMARY"
).to_sql()
# CREATE PARTITION SCHEME [ps_logs] AS PARTITION [pf_logs] ALL TO ([PRIMARY])

SQLServerPartitionFunctionSplitExpression(
    dialect, "pf_logs", date(2026, 1, 15)
).to_sql()
# ALTER PARTITION FUNCTION [pf_logs] () SPLIT RANGE ('2026-01-15')

SQLServerPartitionFunctionMergeExpression(
    dialect, "pf_logs", date(2026, 1, 15)
).to_sql()
# ALTER PARTITION FUNCTION [pf_logs] () MERGE RANGE ('2026-01-15')

SQLServerPartitionSchemeNextUsedExpression(
    dialect, "ps_logs", "PRIMARY"
).to_sql()
# ALTER PARTITION SCHEME [ps_logs] NEXT USED [PRIMARY]

SQLServerSwitchPartitionExpression(
    dialect, "logs", "logs_archive", source_partition=1
).to_sql()
# ALTER TABLE [logs] SWITCH PARTITION 1 TO [logs_archive]

SQLServerDropPartitionSchemeExpression(dialect, "ps_logs").to_sql()
# DROP PARTITION SCHEME [ps_logs]

SQLServerDropPartitionFunctionExpression(dialect, "pf_logs").to_sql()
# DROP PARTITION FUNCTION [pf_logs]
```

`SPLIT RANGE` consumes a destination from the scheme. If the scheme has no
filegroup marked `NEXT USED`, the server refuses the split, so the suggested
`add` / `split` chains emit `NEXT USED` before each `SPLIT RANGE`.

## Suggestions and introspection

SQL Server does not ship a partition-maintenance executor. Partition DDL is
offered through the dialect's **partition-suggestion** protocols -- one per
operation -- and the catalogue side through the engine's own **partition
introspection** family. Together they are the single source for how this
backend handles partitions.

`SQLServerPartitionPlan` remains the owner-agnostic layout description: a
function, its boundaries and direction, and an optional scheme with its
filegroups. It carries no table name and no retention rule. A caller wraps
that plan in the request class of the operation it asks about; each request
declares only the fields its operation reads:

```python
from datetime import date

from rhosocial.activerecord.backend.impl.sqlserver.partition import SQLServerPartitionPlan
from rhosocial.activerecord.backend.suggestion import (
    PartitionAddRequest,
    PartitionBuildRequest,
    PartitionDropRequest,
    PartitionRetentionRequest,
    PartitionStrategy,
)

plan = SQLServerPartitionPlan(
    function="pf_logs",
    data_type="DATE",
    boundaries=(date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)),
    scheme="ps_logs",
    all_filegroup="PRIMARY",
)
strategy = PartitionStrategy.RANGE

build = dialect.suggest_partition_build(
    PartitionBuildRequest(strategy=strategy, keys=("created_at",), definitions=(plan,))
)
add = dialect.suggest_partition_add(
    PartitionAddRequest(
        strategy=strategy, definitions=({**plan.__dict__, "boundary": date(2026, 3, 15)},)
    )
)
drop = dialect.suggest_partition_drop(
    PartitionDropRequest(strategy=strategy, table=plan, names=(date(2026, 1, 1),))
)
retention = dialect.suggest_partition_retention(
    PartitionRetentionRequest(strategy=strategy, table=plan, cutoff=date(2026, 2, 1))
)
```

Each suggestion is one operation's frozen value. `status` is `satisfied` or
`refused`; `state` is `valued` (a tuple of real SQL Server expression nodes the
dialect can render and the caller can execute in order), `absorbed` or
`absent` (no statement chain). A refusal is always `absent` with non-empty
`alternatives`, a tuple of `PartitionOperation` members naming what to ask
instead; `property_reports` says which requested properties were honoured and
why not. The dialect implements nine of the twenty-six operations: `build`,
`add`, `drop`, `exchange`, `merge`, `remove_partitioning`, `retention`, `split`
and `table_drop`. Every other operation has no protocol on this backend, which
is a structural skip (`implemented=False`), not an `absent` value.

What the answers mean in SQL Server terms:

- **`build`** returns the three-tier chain: `CREATE PARTITION FUNCTION`, then
  `CREATE PARTITION SCHEME` when the plan names one, then a `PARTITION BY`
  clause `ON <scheme> (<keys>)` when the plan supplies `keys`. A composite key
  is refused, because the partitioning column is one column (see
  [One partitioning column](#one-partitioning-column)).
- **`table_drop`** returns `DROP TABLE` for the partitioned table; the
  partition scheme and function are separate objects with their own drop
  statements. `PartitionTableDropRequest` takes an expression `Table`
  reference, not a bare name.
- **`add`** and **`split`** return `NEXT USED` (when a scheme is present)
  followed by `ALTER PARTITION FUNCTION ... SPLIT RANGE`. SQL Server has no
  `ADD PARTITION`, so a split is how a partition is added. Splitting moves
  rows.
- **`drop`** and **`merge`** return `ALTER PARTITION FUNCTION ... MERGE RANGE`:
  SQL Server has **no** `DROP PARTITION`. Merging removes one boundary and
  folds its rows into the partition on the left, so it is data-affecting.
- **`exchange`** returns `ALTER TABLE ... SWITCH PARTITION ... TO ...`.
- **`retention`** returns one `MERGE RANGE` per boundary at or before the
  plan's `cutoff`. SQL Server's boundary is the upper bound of the partition to
  its left in both RANGE directions, so `<= cutoff` means the partition ends on
  or before the cutoff. No candidate means a satisfied no-action; a non-RANGE
  strategy or a missing cutoff is refused.
- **`remove_partitioning`** is refused with `rebuild` as the alternative:
  there is no in-place way to change a partitioned table's scheme.

The capability probes on the dialect gate every mutating chain, so a dialect
that withdraws a feature (a pre-2008 version, or a non-Enterprise edition)
refuses rather than emitting SQL the server would reject.

The catalogue side is answered by introspection:

```python
if dialect.supports_partition_metadata_introspection():
    state = backend.introspector.get_partition_state("orders", include_stats=True)
    if state.scheme is not None:
        for bound in state.bounds:
            print(bound.name, bound.upper, bound.row_count)
```

`supports_partition_metadata_introspection()` asks only whether the catalogue
can be read, so it answers on Standard and Express too; the mutating chains
above are `supports_table_partitioning()`'s question and still need the
Enterprise feature set. A `False` from that DDL probe never means a table is
unpartitioned.

`PartitionState` is core's neutral record: an unpartitioned table answers an
empty `PartitionState` whose `scheme` is `None` -- never `None` itself. For a
partitioned table, `key_expression`/`key_columns` name the partitioning column,
`bounds` carries one `PartitionBound` per partition, and `raw` keeps this
engine's own spelling -- the scheme name, the partition function and the
boundary direction. See [Database Introspection](../introspection/README.md)
for the full probe table. The
caller decides which partitions are old, which table to act on, and whether to
execute a suggested chain -- no retention policy is embedded in the backend.

## CREATE TABLE / DROP TABLE plans

`suggest_create_table` and `suggest_drop_table` answer with an ordered plan as
well as the flat statement chain. Both answers carry `steps`, `failure_policy`
and `advisories`; the drop answer also carries `sequence_dispositions`.

```python
from rhosocial.activerecord.backend.suggestion import CreateTableRequest, DropTableRequest

create = dialect.suggest_create_table(CreateTableRequest(table=table))
drop = dialect.suggest_drop_table(
    DropTableRequest(
        table=table,
        inbound_foreign_keys=("order_items.order_id",),
        owned_sequences=("orders_id_seq",),
        external_sequences=("orders_audit_seq",),
    )
)
```

Each step names a role from the closed `TableStepRole` vocabulary and may carry
a rendered `statement`, a `target`, or both:

| Role | SQL Server's plan |
|------|-------------------|
| `GENERATED_KEY_OBJECT` | Never materialised: `IDENTITY` is a column property, and a `SEQUENCE` recipe leaves the name to the caller. |
| `TABLE` | The table itself; its statement is built by the derivation layer. |
| `PARTITION_CHILD` | Never: `ON <scheme>` is a clause of the table, not a child table. |
| `INDEX` | `CREATE INDEX` when the layout splits indexes (SQL Server always splits). |
| `COMMENT` | One step per declared comment; SQL Server writes comments as extended properties. |
| `CONSTRAINT` | Never in SQL Server's plan: primary key, unique, check and foreign keys stay inline in `CREATE TABLE`. Foreign keys are the last constraints there. |
| `DEPENDENT_CONSTRAINT` | An inbound foreign key, dropped before the table. |
| `SEQUENCE` | A sequence with an owner outside the table, dropped after it. |

`failure_policy` is `ATOMIC`: SQL Server DDL joins the surrounding
transaction, so a failed step can be rolled back. `advisories` is therefore
empty. The other policies (`SINGLE_STATEMENT`, `STOP_AND_REPORT`) and the three
advisories exist for backends whose DDL cannot roll back; they never appear
here.

The drop plan is the reverse of the create order: inbound foreign keys first
(`ALTER TABLE ... DROP CONSTRAINT`), then `DROP TABLE`, then sequences that
outlive it. A sequence owned by the table is `KEPT`, because SQL Server has no
table-owned sequence; one owned elsewhere is `EXTERNAL_OWNER` and gets its
explicit `DROP SEQUENCE`.

A refused answer carries `alternatives` and `reason` instead of statements. The
generated-key sub-answer is the common case: asking for `AUTO_INCREMENT` on SQL
Server answers `none / unsupported`, names `IDENTITY` and `SEQUENCE` as
alternatives, and explains that the requested mechanism is never substituted.

The CLI exposes the same pair as `partition plan --op build` (the CREATE-time
partition clause) and `partition plan` / `partition apply --op table_drop`;
see [CLI usage](../cli/README.md).

## Boundaries and ranges

SQL Server requires boundary values in ascending order and supports one
direction per function:

- `RANGE RIGHT` (default): the boundary value belongs to the partition on the
  right. With boundaries `2026-01-01`, `2026-02-01`, `2026-03-01`, the rows
  are `(-inf, 2026-01-01)`, `[2026-01-01, 2026-02-01)`,
  `[2026-02-01, 2026-03-01)`, `[2026-03-01, +inf)`.
- `RANGE LEFT`: the boundary value belongs to the partition on the left.

A plan sorts its boundaries and refuses duplicates. Removing a boundary with
`MERGE RANGE` does not change the other boundaries; it only widens one
partition to absorb its neighbour.

## Test coverage

The offline suites in
`tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/`
cover every family without a server: `test_partition_expressions.py` asserts the
rendered statement text, `test_partition_syntax_matrix.py` checks the plan and
DDL matrix, and `test_partition_suggestions.py` checks the eight suggestion
protocols, their tri-state values, and the one-column partition-key rule. The
plan and introspection records are covered alongside them; no live
partition-maintenance suite remains.
