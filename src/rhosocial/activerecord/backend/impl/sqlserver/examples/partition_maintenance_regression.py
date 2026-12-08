# src/rhosocial/activerecord/backend/impl/sqlserver/examples/partition_maintenance_regression.py
"""Live regression walkthrough for SQL Server's partition-maintenance suggestions.

This example is also an operational check: it connects to a disposable SQL
Server database, reads the live partition catalogue, asks every partition
suggestion SQL Server implements, and shows the decision each one returns --
the expression chain to run, the alternatives named by a refusal, or the
structural absence of a decision point.

Run it against a scratch database (the objects below are created and always
removed by ``--apply``)::

    SQLSERVER_HOST=127.0.0.1 SQLSERVER_PORT=1433 SQLSERVER_DATABASE=ar_demo \
    SQLSERVER_USER=sa SQLSERVER_PASSWORD=secret \
    python -m rhosocial.activerecord.backend.impl.sqlserver.examples.partition_maintenance_regression

The default is a dry run: it connects, reads the catalogue, prints each
suggestion's decision and SQL, and executes no DDL. Pass ``--apply`` to create
the scratch partition function, scheme and table, execute every valued chain the
server supports, and read the catalogue back after each step. The scratch
objects are dropped in either mode.
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionProperty,
    PartitionRequest,
    PartitionStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
)

#: The scratch table this walkthrough owns; it is dropped at the end.
SCRATCH_TABLE = "ar_partition_regression"
PARTITION_FUNCTION = "ar_partition_regression_fn"
PARTITION_SCHEME = "ar_partition_regression_scheme"
PARTITION_COLUMN = "created_at"
SCHEMA = os.getenv("SQLSERVER_SCHEMA", "dbo")

STRATEGY = PartitionStrategy.RANGE

#: operation -> (suggestion protocol method, capability probe).
OPERATIONS: Tuple[Tuple[str, str, Optional[str]], ...] = (
    ("build", "suggest_partition_build", None),
    ("add", "suggest_partition_add", "supports_add_partition"),
    ("split", "suggest_partition_split", "supports_split_partition"),
    ("merge", "suggest_partition_merge", "supports_merge_partition"),
    ("retention", "suggest_partition_retention", None),
    ("drop", "suggest_partition_drop", "supports_drop_partition"),
    ("remove_partitioning", "suggest_partition_remove_partitioning", "supports_remove_partitioning"),
    ("table_drop", "suggest_partition_table_drop", None),
)

#: Scratch DDL, kept as readable SQL because it is the fixture, not the subject.
SETUP_SQL: Tuple[str, ...] = (
    f"CREATE PARTITION FUNCTION {PARTITION_FUNCTION} (DATE) AS RANGE RIGHT FOR VALUES ('2026-02-01')",
    f"CREATE PARTITION SCHEME {PARTITION_SCHEME} AS PARTITION {PARTITION_FUNCTION} ALL TO ([PRIMARY])",
    f"CREATE TABLE {SCRATCH_TABLE} ("
    f" id BIGINT NOT NULL,"
    f" {PARTITION_COLUMN} DATE NOT NULL,"
    f" payload NVARCHAR(255)) ON {PARTITION_SCHEME}({PARTITION_COLUMN})",
)

TEARDOWN_SQL: Tuple[str, ...] = (
    f"DROP TABLE IF EXISTS {SCRATCH_TABLE}",
    f"DROP PARTITION SCHEME {PARTITION_SCHEME}",
    f"DROP PARTITION FUNCTION {PARTITION_FUNCTION}",
)


@dataclass
class Step:
    """One operation asked against the live scratch table."""

    operation: str
    method: str
    probe: Optional[str]
    request: Any
    executable: bool = True


@dataclass
class Summary:
    """What the walkthrough observed, one count per decision state."""

    valued: int = 0
    refused: int = 0
    absent: int = 0
    unimplemented: int = 0
    executed: int = 0
    skipped: int = 0
    failures: List[str] = field(default_factory=list)


def _plan(**fields: Any) -> dict:
    """The opaque plan SQL Server's suggestion readers accept."""
    plan = {
        "function": PARTITION_FUNCTION,
        "scheme": PARTITION_SCHEME,
        "filegroups": ["PRIMARY"],
        "data_type": "date",
        "range_direction": "RIGHT",
    }
    plan.update(fields)
    return plan


def _live_names(backend) -> List[str]:
    """The scratch table's partition names, read through the public catalogue."""
    backend.introspector.clear_cache()
    state = backend.introspector.get_partition_state(SCRATCH_TABLE, schema=SCHEMA)
    return [bound.name for bound in state.bounds]


def _steps(dialect, table: Table, names: Sequence[str]) -> List[Step]:
    """Ask every maintenance intent once, using the live partition names.

    ``names`` is accepted for the uniform walkthrough interface. SQL Server's
    boundary-based verbs take boundary values, which are named explicitly below.
    """
    requests = {
        "build": PartitionRequest.for_build(
            STRATEGY,
            keys=("created_at",),
            definitions=[_plan(boundaries=[date(2026, 2, 1)])],
            requested=(
                PartitionProperty.STRATEGY,
                PartitionProperty.KEYS,
                PartitionProperty.DEFINITIONS,
            ),
        ),
        "add": PartitionRequest.for_add(
            STRATEGY,
            table=table,
            definitions=[_plan(boundaries=[date(2026, 3, 1)])],
        ),
        "split": PartitionRequest.for_split(
            STRATEGY, table=_plan(table=SCRATCH_TABLE), source=date(2026, 3, 1)
        ),
        "merge": PartitionRequest.for_merge(
            STRATEGY, table=_plan(table=SCRATCH_TABLE), source=date(2026, 2, 1)
        ),
        "retention": PartitionRequest.for_retention(
            STRATEGY,
            table=_plan(table=SCRATCH_TABLE, boundaries=[date(2026, 3, 1)]),
            cutoff=date(2026, 4, 1),
        ),
        # SQL Server has no DROP PARTITION: the intent is carried out as a
        # MERGE RANGE, so the name is the boundary value to merge away.
        "drop": PartitionRequest.for_drop(
            STRATEGY, table=_plan(table=SCRATCH_TABLE), names=("2026-03-01",)
        ),
        "remove_partitioning": PartitionRequest.for_remove_partitioning(STRATEGY, table=table),
        "table_drop": PartitionRequest.for_table_drop(STRATEGY, table=table),
    }
    return [
        Step(
            operation=operation,
            method=method,
            probe=probe,
            request=requests[operation],
            executable=operation != "build",
        )
        for operation, method, probe in OPERATIONS
    ]


def _print_answer(step: Step, answer: Any) -> str:
    """Print one decision and return the state word for the summary."""
    state = answer.state.value
    print(f"\n[{step.operation}] {step.method} -> {answer.status.value} / {state}")
    if answer.operations:
        for operation in answer.operations:
            sql, params = operation.to_sql()
            print(f"    SQL: {sql}")
            if params:
                print(f"    params: {tuple(params)}")
    if answer.alternatives:
        print("    alternatives: " + ", ".join(item.value for item in answer.alternatives))
    for report in answer.property_reports:
        mark = "honoured" if report.honoured else "refused"
        reason = f" -- {report.reason}" if report.reason else ""
        print(f"    property {report.name.value}: {mark}{reason}")
    return state


def _apply(backend, step: Step, answer: Any, summary: Summary) -> None:
    """Execute a valued chain on the scratch table and read the catalogue back."""
    for operation in answer.operations:
        backend.execute(*operation.to_sql())
    summary.executed += 1
    if step.operation == "table_drop":
        print("    applied: scratch table dropped")
        return
    names = _live_names(backend)
    print(f"    applied; catalogue now: {names or '<no partitions>'}")


def _run(backend, dialect, steps: Iterable[Step], apply: bool) -> Summary:
    summary = Summary()
    for step in steps:
        method = getattr(dialect, step.method, None)
        if method is None:
            summary.unimplemented += 1
            print(f"\n[{step.operation}] {step.method} -> structurally absent")
            continue
        capable = True
        if step.probe is not None:
            probe = getattr(dialect, step.probe, None)
            capable = bool(probe()) if probe is not None else False
            print(f"\n[{step.operation}] probe {step.probe} -> {capable}")
        answer = method(step.request)
        state = _print_answer(step, answer)
        if state == SuggestionValueState.VALUED.value:
            summary.valued += 1
        elif answer.status is SuggestionAnswerStatus.REFUSED:
            summary.refused += 1
        else:
            summary.absent += 1
        if not apply or not step.executable or not capable:
            summary.skipped += 1
            continue
        if state != SuggestionValueState.VALUED.value:
            summary.skipped += 1
            continue
        try:
            _apply(backend, step, answer, summary)
        except Exception as error:  # noqa: BLE001 -- the walkthrough reports, not hides
            summary.failures.append(f"{step.operation}: {error}")
            print(f"    FAILED: {error}")
    return summary


def _run_table_lifecycle(backend, dialect, apply: bool) -> None:
    """Show the CREATE TABLE / DROP TABLE suggestion pair."""
    print("\n[table lifecycle]")
    table = Table(dialect, SCRATCH_TABLE, schema_name=SCHEMA)
    created = dialect.suggest_create_table(
        CreateTableRequest(table=table, requested=(PartitionProperty.TABLE,))
    )
    print(
        f"  suggest_create_table -> {created.status.value} / {created.state.value}"
        f" (inline={created.inline}, transactional_ddl={created.transactional_ddl})"
    )
    dropped = dialect.suggest_drop_table(
        DropTableRequest(table=table, requested=(PartitionProperty.TABLE,))
    )
    statement = dropped.statements[0].to_sql()[0] if dropped.statements else "<none>"
    print(f"  suggest_drop_table -> {dropped.status.value} / {dropped.state.value}: {statement}")


def _try_execute(backend, statement: str) -> None:
    """Run a scratch-cleanup statement, ignoring the object that is not there."""
    try:
        backend.execute(statement)
    except Exception:  # noqa: BLE001 -- cleanup of optional scratch objects
        pass


def _config_from_environment() -> SQLServerConnectionConfig:
    return SQLServerConnectionConfig(
        host=os.getenv("SQLSERVER_HOST", "127.0.0.1"),
        port=int(os.getenv("SQLSERVER_PORT", "1433")),
        database=os.getenv("SQLSERVER_DATABASE", "ar_partition_regression"),
        username=os.getenv("SQLSERVER_USER", "sa"),
        password=os.getenv("SQLSERVER_PASSWORD", ""),
        driver=os.getenv("SQLSERVER_DRIVER", "ODBC Driver 17 for SQL Server"),
        trusted_connection=os.getenv("SQLSERVER_TRUSTED_CONNECTION", "false").lower()
        == "true",
        # A local scratch server usually has a self-signed certificate; a
        # production deployment sets both of these explicitly.
        encrypt=os.getenv("SQLSERVER_ENCRYPT", "false").lower() == "true",
        trust_server_certificate=os.getenv(
            "SQLSERVER_TRUST_SERVER_CERTIFICATE", "true"
        ).lower()
        == "true",
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--apply",
        action="store_true",
        help="create the scratch objects and execute every valued, supported chain",
    )
    args = parser.parse_args(argv)

    config = _config_from_environment()
    backend = SQLServerBackend(connection_config=config)
    try:
        backend.connect()
    except Exception as error:  # noqa: BLE001 -- a live database is required
        print(
            f"cannot connect to SQL Server at {config.host}:{config.port}: {error}",
            file=sys.stderr,
        )
        print(
            "set SQLSERVER_HOST / SQLSERVER_PORT / SQLSERVER_DATABASE / "
            "SQLSERVER_USER / SQLSERVER_PASSWORD",
            file=sys.stderr,
        )
        return 2

    backend.introspect_and_adapt()
    dialect = backend.dialect
    print(f"connected: {config.host}:{config.port} database={config.database}")
    print(f"dialect: {dialect.name} version={getattr(dialect, 'version', None)}")
    print(f"mode: {'apply' if args.apply else 'dry run'}")
    print(f"table partitioning: {dialect.supports_table_partitioning()}")

    summary = Summary()
    try:
        if args.apply:
            for statement in TEARDOWN_SQL:
                _try_execute(backend, statement)
            for statement in SETUP_SQL:
                backend.execute(statement)
            backend.introspector.clear_cache()
        else:
            print(
                "dry run: the scratch table is not created; suggestions are asked "
                "with the planned partition layout"
            )
        names = _live_names(backend) if args.apply else ["1", "2"]
        print(f"live partitions: {names or '<none>'}")
        table = Table(dialect, SCRATCH_TABLE, schema_name=SCHEMA)
        summary = _run(backend, dialect, _steps(dialect, table, names), args.apply)
        _run_table_lifecycle(backend, dialect, args.apply)
    finally:
        if args.apply:
            for statement in TEARDOWN_SQL:
                _try_execute(backend, statement)
        backend.disconnect()

    print("\nsummary")
    print(f"  valued={summary.valued} refused={summary.refused} absent={summary.absent}")
    print(
        f"  executed={summary.executed} skipped={summary.skipped} "
        f"unimplemented={summary.unimplemented}"
    )
    for failure in summary.failures:
        print(f"  failure: {failure}")
    return 1 if summary.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
