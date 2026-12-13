# docs/examples/ar-migration/02_partition_lifecycle.py
"""Offline SQL Server partition LIFECYCLE suggestions -- no connection, no ctx.apply().

SQL Server has no ``ADD PARTITION`` and no ``DROP PARTITION``. A boundary is
added with SPLIT RANGE and removed with MERGE RANGE -- both move rows, so they
are data-affecting, not metadata-only. This script renders the real chains for
each lifecycle point. Every SQL line printed comes from ``expr.to_sql()[0]``;
the only non-SQL output is short status text for declined/no-op suggestions.

Run from the repository root:

    $env:PYTHONPATH = 'src'
    .venv3.14\\Scripts\\python.exe docs/examples/ar-migration/02_partition_lifecycle.py
"""

from datetime import date, datetime
from decimal import Decimal

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import (
    PartitionAddRequest,
    PartitionBuildRequest,
    PartitionDropRequest,
    PartitionMergeRequest,
    PartitionRemovePartitioningRequest,
    PartitionRetentionRequest,
    PartitionSplitRequest,
    PartitionStrategy,
    PartitionTableDropRequest,
)

DIALECT = SQLServerDialect((16, 0, 0))

RANGE = PartitionStrategy.RANGE


def render(suggestion):
    """Print one suggestion's chain. SQL text is read only from ``to_sql()``."""
    if suggestion.operations:
        for expr in suggestion.operations:
            print(f"  {expr.to_sql()[0]}")
    elif suggestion.alternatives:
        alternatives = ", ".join(item.value for item in suggestion.alternatives)
        print(f"  refused (alternatives: {alternatives})")
    else:
        print("  no action (nothing to do)")


def base_plan(**overrides):
    """A DATE RANGE plan with a scheme, so NEXT USED can be shown on splits."""
    plan = {
        "function": "pf_logs",
        "data_type": "DATE",
        "boundaries": (date(2026, 1, 1), date(2026, 2, 1)),
        "scheme": "ps_logs",
        "all_filegroup": "PRIMARY",
    }
    plan.update(overrides)
    return plan


def scenario_add():
    """ADD a new boundary: NEXT USED on the scheme, then SPLIT RANGE (moves rows)."""
    print("== 1. ADD a boundary = NEXT USED + SPLIT RANGE (data-affecting) ==")
    plan = base_plan(boundary=date(2026, 3, 1))
    render(DIALECT.suggest_partition_add(PartitionAddRequest(strategy=RANGE, definitions=(plan,))))


def scenario_split():
    """SPLIT an existing populated range at a mid-point: rows move to a new partition."""
    print("== 2. SPLIT an existing range = NEXT USED + SPLIT RANGE (data-affecting) ==")
    plan = base_plan(boundary=date(2026, 1, 15))
    render(DIALECT.suggest_partition_split(PartitionSplitRequest(strategy=RANGE, table=plan)))


def scenario_drop():
    """DROP a partition: MERGE RANGE, never DROP PARTITION (rows move out)."""
    print("== 3. DROP a partition = MERGE RANGE, not DROP PARTITION (data-affecting) ==")
    # With no explicit ``names``, DROP acts on the oldest boundary.
    render(DIALECT.suggest_partition_drop(PartitionDropRequest(strategy=RANGE, table=base_plan())))


def scenario_merge():
    """MERGE with an explicit boundary: the boundary itself is removed."""
    print("== 4. MERGE an explicit boundary = MERGE RANGE (data-affecting) ==")
    plan = base_plan(boundary=date(2026, 1, 1))
    render(DIALECT.suggest_partition_merge(PartitionMergeRequest(strategy=RANGE, table=plan)))


def scenario_retention():
    """RETENTION merges every boundary at or before the cutoff, in order."""
    print("== 5. RETENTION = one MERGE RANGE per boundary <= cutoff ==")
    plan = base_plan(
        boundaries=(date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)),
        cutoff=date(2026, 2, 1),
    )
    render(
        DIALECT.suggest_partition_retention(
            PartitionRetentionRequest(strategy=RANGE, table=plan, cutoff=plan["cutoff"])
        )
    )

    print("  -- numeric boundaries, cutoff given as text:")
    numeric = {
        "function": "pf_amount",
        "data_type": "DECIMAL(10, 2)",
        "boundaries": (Decimal("10.5"), Decimal("20.5"), Decimal("30.5")),
        "cutoff": "20.5",
    }
    render(
        DIALECT.suggest_partition_retention(
            PartitionRetentionRequest(strategy=RANGE, table=numeric, cutoff=numeric["cutoff"])
        )
    )

    print("  -- DATETIME2 boundaries:")
    stamps = {
        "function": "pf_events",
        "data_type": "DATETIME2",
        "boundaries": (datetime(2026, 1, 1), datetime(2026, 3, 1)),
        "cutoff": datetime(2026, 2, 1),
    }
    render(
        DIALECT.suggest_partition_retention(
            PartitionRetentionRequest(strategy=RANGE, table=stamps, cutoff=stamps["cutoff"])
        )
    )


def scenario_scaffolding():
    """Scaffolding teardown has a fixed order; in-place removal must be rebuilt."""
    print("== 6. TABLE DROP = DROP TABLE (scheme and function are separate) ==")
    render(
        DIALECT.suggest_partition_table_drop(
            PartitionTableDropRequest(
                strategy=RANGE, table=Table(DIALECT, "ar_logs", schema_name="dbo")
            )
        )
    )

    print("== 7. REMOVE PARTITIONING = refused; rebuild the table instead ==")
    render(
        DIALECT.suggest_partition_remove_partitioning(
            PartitionRemovePartitioningRequest(strategy=RANGE)
        )
    )


def scenario_version_gate():
    """A (9, 0, 0) dialect withdraws every chain that mutates partitions."""
    print("== 8. version gate: SQLServerDialect((9, 0, 0)) declines ==")
    old = SQLServerDialect((9, 0, 0))
    plan = base_plan(boundary=date(2026, 3, 1), cutoff=date(2026, 2, 1))
    requests = {
        "build": (
            old.suggest_partition_build,
            PartitionBuildRequest(strategy=RANGE, definitions=(plan,), keys=("created_at",)),
        ),
        "add": (
            old.suggest_partition_add,
            PartitionAddRequest(strategy=RANGE, definitions=(plan,)),
        ),
        "drop": (
            old.suggest_partition_drop,
            PartitionDropRequest(strategy=RANGE, table=plan, names=(plan["boundary"],)),
        ),
        "split": (
            old.suggest_partition_split,
            PartitionSplitRequest(strategy=RANGE, table=plan, source=plan["boundary"]),
        ),
        "merge": (
            old.suggest_partition_merge,
            PartitionMergeRequest(strategy=RANGE, table=plan, source=plan["boundary"]),
        ),
        "retention": (
            old.suggest_partition_retention,
            PartitionRetentionRequest(strategy=RANGE, table=plan, cutoff=plan["cutoff"]),
        ),
        "table_drop": (
            old.suggest_partition_table_drop,
            PartitionTableDropRequest(
                strategy=RANGE, table=Table(old, "ar_logs", schema_name="dbo")
            ),
        ),
    }
    for name, (method, request) in requests.items():
        suggestion = method(request)
        print(f"  {name}: {suggestion.status.value} / {suggestion.state.value}")


def main():
    print("SQL Server partition LIFECYCLE suggestions (offline, version 16.0.0)")
    scenario_add()
    scenario_split()
    scenario_drop()
    scenario_merge()
    scenario_retention()
    scenario_scaffolding()
    scenario_version_gate()


if __name__ == "__main__":
    main()
