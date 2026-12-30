# src/rhosocial/activerecord/backend/impl/sqlserver/cli/partition.py
"""SQL Server ``partition`` command.

The shared Backend CLI owns the ``partition`` vocabulary, request
construction, formatting and exit codes. This module supplies what only SQL
Server can answer: the adapter (this repo's connection flags,
``SQLServerBackend``, a ``Table`` resolver and the plan reader its suggestion
layer expects) and extra verbs for the vendor objects outside the shared
operation vocabulary -- partition functions, partition schemes, ``NEXT USED``
and the catalogue questions behind them.

SQL Server's suggestion layer reads an opaque *plan* rather than a core
``PartitionDefinitionExpression``. A plan field is written ``NAME=VALUE``; one
``--definition`` or ``--target`` argument may carry several fields separated by
``;`` (``function=pf_events; scheme=ps_events; filegroups=PRIMARY``), and the
``filegroups``/``boundaries`` fields accept comma-separated lists.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable, Dict, Iterable, List, Sequence, TextIO

from rhosocial.activerecord.backend.cli import partition as shared
from rhosocial.activerecord.backend.expression.objects import Table

from ..backend import SQLServerBackend
from ..expression.query_parts.partition import (
    SQLServerDropPartitionFunctionExpression,
    SQLServerDropPartitionSchemeExpression,
    SQLServerPartitionBoundaryQueryStatement,
    SQLServerPartitionFunctionExpression,
    SQLServerPartitionFunctionQueryStatement,
    SQLServerPartitionRangeQueryStatement,
    SQLServerPartitionSchemeExpression,
    SQLServerPartitionSchemeNextUsedExpression,
    SQLServerPartitionSchemeQueryStatement,
    SQLServerPartitionTableQueryStatement,
    validate_partition_data_type,
)
from .connection import add_connection_args, resolve_connection_config_from_args

__all__ = [
    "SQLServerPartitionCliAdapter",
    "create_parser",
    "handle",
    "run",
]

#: Plan fields whose value is a comma-separated list rather than one word.
_LIST_FIELDS = frozenset({"boundaries", "filegroups"})

#: Plan fields that are partition numbers when their value is all digits.
_INT_FIELDS = frozenset({"count", "partition", "source_partition", "target_partition"})


def _plan_value(name: str, value: str) -> Any:
    """Read one ``NAME=VALUE`` plan field as the type its reader expects."""
    if name in _LIST_FIELDS:
        return [item.strip() for item in value.split(",") if item.strip()]
    if name in _INT_FIELDS and value.lstrip("-").isdigit():
        return int(value)
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered in ("none", "null"):
        return None
    return value


def _parse_plan(text: str) -> Dict[str, Any]:
    """Turn ``NAME=VALUE[;NAME=VALUE...]`` into one suggestion plan."""
    plan: Dict[str, Any] = {}
    for item in text.split(";"):
        item = item.strip()
        if not item:
            continue
        name, separator, value = item.partition("=")
        name = name.strip()
        if not separator or not name:
            raise ValueError(f"expected NAME=VALUE, got {item!r}")
        plan[name] = _plan_value(name, value.strip())
    if not plan:
        raise ValueError("empty plan")
    return plan


class SQLServerPartitionCliAdapter:
    """The SQL Server half of the shared ``partition`` command."""

    def add_connection_args(self, parser: argparse.ArgumentParser) -> None:
        """Add this repo's SQL Server connection flags to *parser*."""
        add_connection_args(parser)

    def open_backend(self, args: argparse.Namespace) -> SQLServerBackend:
        """Connect a SQL Server backend for *args*; the caller disconnects it."""
        config = resolve_connection_config_from_args(args)
        backend = SQLServerBackend(connection_config=config)
        backend.connect()
        return backend

    def resolve_table(self, backend: Any, args: argparse.Namespace) -> Table:
        """Resolve ``--table``/``--schema``/``--catalog`` to an expression Table."""
        return Table(
            backend.dialect,
            args.table,
            schema_name=args.schema,
            catalog_name=args.catalog,
        )

    def make_definition(self, dialect: Any, text: str) -> Any:
        """Parse one ``--definition``/``--target`` argument into a plan fragment."""
        return _parse_plan(text)

    def make_plan(self, dialect: Any, fields: Sequence[str]) -> Dict[str, Any]:
        """Create one opaque plan from repeated ``--plan-field`` values.

        Each flag carries ``NAME=VALUE[;NAME=VALUE...]``; later fields win, so
        a caller can start from a base plan and override one entry.
        """
        plan: Dict[str, Any] = {}
        for text in fields:
            plan.update(_parse_plan(text))
        return plan

    def make_subpartition(self, dialect: Any, text: str) -> None:
        """SQL Server has no subpartitioning, so there is nothing to create."""
        return None


#: One adapter instance serves the parser and every invocation.
_ADAPTER = SQLServerPartitionCliAdapter()


def _add_format(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("table", "json"), default="table")


def _add_yes(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--yes", action="store_true", help="Confirm execution")


def _add_function_create(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("function-create", help="Create a partition function")
    parser.add_argument("--name", required=True, help="Partition function name")
    parser.add_argument("--data-type", required=True, help="Column type, e.g. DATE or INT")
    parser.add_argument(
        "--boundary",
        action="append",
        required=True,
        help="Boundary value (repeatable)",
    )
    parser.add_argument(
        "--range-direction",
        type=str.upper,
        choices=("LEFT", "RIGHT"),
        default="RIGHT",
        help="Which side of a boundary belongs to the upper partition",
    )
    _add_yes(parser)
    adapter.add_connection_args(parser)


def _add_function_drop(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("function-drop", help="Drop a partition function")
    parser.add_argument("--name", required=True, help="Partition function name")
    _add_yes(parser)
    adapter.add_connection_args(parser)


def _add_function_list(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("function-list", help="List partition functions and their boundaries")
    parser.add_argument("--name", default=None, help="Narrow to one function")
    _add_format(parser)
    adapter.add_connection_args(parser)


def _add_scheme_create(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("scheme-create", help="Create a partition scheme")
    parser.add_argument("--name", required=True, help="Partition scheme name")
    parser.add_argument("--function", required=True, help="Partition function name")
    storage = parser.add_mutually_exclusive_group(required=True)
    storage.add_argument("--filegroup", action="append", help="Destination filegroup (repeatable)")
    storage.add_argument(
        "--all-filegroup", default=None, help="Place every partition on one filegroup"
    )
    _add_yes(parser)
    adapter.add_connection_args(parser)


def _add_scheme_drop(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("scheme-drop", help="Drop a partition scheme")
    parser.add_argument("--name", required=True, help="Partition scheme name")
    _add_yes(parser)
    adapter.add_connection_args(parser)


def _add_scheme_list(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("scheme-list", help="List partition schemes and their destinations")
    parser.add_argument("--name", default=None, help="Narrow to one scheme")
    parser.add_argument("--function", default=None, help="Narrow to one function")
    _add_format(parser)
    adapter.add_connection_args(parser)


def _add_next_used(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("next-used", help="Mark the filegroup the next SPLIT RANGE consumes")
    parser.add_argument("--scheme", required=True, help="Partition scheme name")
    parser.add_argument("--filegroup", required=True, help="Filegroup to mark")
    _add_yes(parser)
    adapter.add_connection_args(parser)


def _add_table_list(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("table-list", help="List tables built on a partition scheme")
    parser.add_argument("--table", default=None, help="Narrow to one table")
    parser.add_argument("--schema", default=None, help="Narrow to one schema")
    parser.add_argument("--scheme", default=None, help="Narrow to one scheme")
    _add_format(parser)
    adapter.add_connection_args(parser)


def _add_range(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser("range", help="Show one table's partitions, bounds, rows and pages")
    parser.add_argument("--table", required=True, help="Table name")
    parser.add_argument("--schema", default=None, help="Schema override")
    _add_format(parser)
    adapter.add_connection_args(parser)


def _add_boundary(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    parser = verbs.add_parser(
        "boundary", help="Ask whether a boundary already exists in a function"
    )
    parser.add_argument("--function", required=True, help="Partition function name")
    parser.add_argument("--data-type", required=True, help="The function's column type")
    parser.add_argument("--boundary", required=True, help="Boundary value to look for")
    _add_format(parser)
    adapter.add_connection_args(parser)


def _register_extra(verbs: Any, adapter: SQLServerPartitionCliAdapter) -> None:
    """Add SQL Server's own verbs under the shared ``partition`` group."""
    for add_verb in (
        _add_function_create,
        _add_function_drop,
        _add_function_list,
        _add_scheme_create,
        _add_scheme_drop,
        _add_scheme_list,
        _add_next_used,
        _add_table_list,
        _add_range,
        _add_boundary,
    ):
        add_verb(verbs, adapter)


def create_parser(subparsers: Any) -> None:
    """Register the ``partition`` group on the SQL Server CLI's *subparsers*."""
    shared.register(subparsers, _ADAPTER, extra=_register_extra)


def _cell(value: Any) -> str:
    """Format one query cell for the plain-text table."""
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "True" if value else "False"
    return str(value)


def _format_rows(rows: Iterable[Dict[str, Any]], fmt: str, out: TextIO) -> int:
    """Print catalogue rows as JSON or as an aligned plain-text table."""
    rows = list(rows)
    if fmt == "json":
        print(json.dumps(rows, indent=2, default=str), file=out)
        return shared.EXIT_ACTION
    if not rows:
        print("<no rows>", file=out)
        return shared.EXIT_ACTION
    columns = list(rows[0])
    cells = [[_cell(row.get(column)) for column in columns] for row in rows]
    widths = [
        max([len(column)] + [len(row[index]) for row in cells])
        for index, column in enumerate(columns)
    ]
    print("  ".join(column.ljust(widths[index]) for index, column in enumerate(columns)), file=out)
    for row in cells:
        print("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)), file=out)
    return shared.EXIT_ACTION


#: SQL Server reports partition storage in 8 KiB pages (``used_page_count``).
_PAGE_BYTES = 8192


def _partition_records(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Turn ``range`` catalogue rows into the shared partition view's records.

    The normaliser reads several catalogue spellings, so the structured
    ``bound`` and the flat ``lower``/``upper``/``values`` fields are both
    filled: a backend that reports one shape still formats.  ``size_bytes`` is
    the page count converted, because SQL Server reports pages rather than
    bytes.
    """
    records: List[Dict[str, Any]] = []
    for row in rows:
        pages = row.get("used_page_count")
        lower = row.get("low_boundary")
        upper = row.get("high_boundary")
        records.append(
            {
                "partition_name": str(row.get("partition_number")),
                "partition_method": "RANGE",
                "bound": {"lower": lower, "upper": upper},
                "lower": lower,
                "upper": upper,
                "values": [],
                "row_count": row.get("row_count"),
                "size_bytes": (
                    int(pages) * _PAGE_BYTES if isinstance(pages, (int, float)) else None
                ),
            }
        )
    return records


def _format_partition_rows(rows: Iterable[Dict[str, Any]], out: TextIO) -> int:
    """Print a partition listing through the shared rich view.

    Falls back to the aligned plain-text table when rich -- or a core without
    the partition formatter -- is unavailable, so the listing is never lost.
    """
    rows = list(rows)
    try:
        from rhosocial.activerecord.backend.output_rich import RichOutputProvider
        from rich.console import Console
    except ImportError:
        return _format_rows(rows, "table", out)
    provider = RichOutputProvider(Console(file=out))
    try:
        display = provider.display_partitions
    except AttributeError:
        return _format_rows(rows, "table", out)
    display(_partition_records(rows), title="Partitions")
    return shared.EXIT_ACTION


def _apply(
    backend: Any,
    args: argparse.Namespace,
    out: TextIO,
    expression: Any,
) -> int:
    """Show one DDL statement and execute it only when ``--yes`` was given."""
    sql, params = expression.to_sql()
    print(sql, file=out)
    if params:
        print(f"  params: {tuple(params)}", file=out)
    if not args.yes:
        print("not applied: pass --yes to execute", file=out)
        return shared.EXIT_USAGE
    backend.execute(sql, params)
    print("applied", file=out)
    return shared.EXIT_ACTION


def _query(backend: Any, statement: Any) -> List[Dict[str, Any]]:
    """Execute one catalogue statement and return its rows."""
    sql, params = statement.to_sql()
    result = backend.execute(sql, params)
    return list(result.data or [])


def _function_create(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    data_type = validate_partition_data_type(args.data_type)
    expression = SQLServerPartitionFunctionExpression(
        backend.dialect,
        args.name,
        data_type,
        args.boundary,
        range_direction=args.range_direction,
    )
    return _apply(backend, args, out, expression)


def _function_drop(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    expression = SQLServerDropPartitionFunctionExpression(backend.dialect, args.name)
    return _apply(backend, args, out, expression)


def _function_list(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    statement = SQLServerPartitionFunctionQueryStatement(backend.dialect, function_name=args.name)
    return _format_rows(_query(backend, statement), args.format, out)


def _scheme_create(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    expression = SQLServerPartitionSchemeExpression(
        backend.dialect,
        args.name,
        args.function,
        args.filegroup or [],
        all_filegroup=args.all_filegroup,
    )
    return _apply(backend, args, out, expression)


def _scheme_drop(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    expression = SQLServerDropPartitionSchemeExpression(backend.dialect, args.name)
    return _apply(backend, args, out, expression)


def _scheme_list(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    statement = SQLServerPartitionSchemeQueryStatement(
        backend.dialect, scheme_name=args.name, function_name=args.function
    )
    return _format_rows(_query(backend, statement), args.format, out)


def _next_used(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    expression = SQLServerPartitionSchemeNextUsedExpression(
        backend.dialect, args.scheme, args.filegroup
    )
    return _apply(backend, args, out, expression)


def _table_list(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    statement = SQLServerPartitionTableQueryStatement(
        backend.dialect,
        table_name=args.table,
        schema=args.schema,
        scheme_name=args.scheme,
    )
    return _format_rows(_query(backend, statement), args.format, out)


def _range(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    statement = SQLServerPartitionRangeQueryStatement(
        backend.dialect, table_name=args.table, schema=args.schema
    )
    rows = _query(backend, statement)
    if args.format == "json":
        return _format_rows(rows, "json", out)
    return _format_partition_rows(rows, out)


def _boundary(args: argparse.Namespace, backend: Any, out: TextIO) -> int:
    statement = SQLServerPartitionBoundaryQueryStatement(
        backend.dialect,
        function_name=args.function,
        data_type=args.data_type,
        boundary_value=args.boundary,
    )
    rows = _query(backend, statement)
    exists = bool(rows[0].get("boundary_exists")) if rows else False
    if args.format == "json":
        payload = {
            "function": args.function,
            "data_type": args.data_type,
            "boundary": args.boundary,
            "exists": exists,
        }
        print(json.dumps(payload, indent=2), file=out)
    else:
        print(f"function: {args.function}  type: {args.data_type}", file=out)
        print(f"boundary {args.boundary}: {'present' if exists else 'absent'}", file=out)
    return shared.EXIT_ACTION


_EXTRA_HANDLERS: Dict[str, Callable[[argparse.Namespace, Any, TextIO], int]] = {
    "function-create": _function_create,
    "function-drop": _function_drop,
    "function-list": _function_list,
    "scheme-create": _scheme_create,
    "scheme-drop": _scheme_drop,
    "scheme-list": _scheme_list,
    "next-used": _next_used,
    "table-list": _table_list,
    "range": _range,
    "boundary": _boundary,
}


def _run_extra(args: argparse.Namespace, out: TextIO) -> int:
    """Open one connection, run one vendor verb, and close it again."""
    try:
        backend = _ADAPTER.open_backend(args)
    except Exception as error:  # noqa: BLE001 -- reported as the CLI's exit code
        print(f"cannot connect: {error}", file=out)
        return shared.EXIT_EXECUTION
    try:
        try:
            backend.introspect_and_adapt()
        except Exception:  # noqa: BLE001 -- an unadapted dialect still formats
            pass
        return _EXTRA_HANDLERS[args.partition_command](args, backend, out)
    except Exception as error:  # noqa: BLE001 -- reported as the CLI's exit code
        print(f"error: {error}", file=out)
        return shared.EXIT_EXECUTION
    finally:
        backend.disconnect()


def run(args: argparse.Namespace, out: TextIO = sys.stdout) -> int:
    """Handle one ``partition`` invocation and return its exit code."""
    if args.is_async:
        print("partition does not support --async", file=out)
        return shared.EXIT_USAGE
    # ``--subpartition`` is declared on plan/apply alone; the vendor verbs and
    # the listings never carry it, so the refusal is scoped to the verbs that
    # can actually be given one.
    if args.partition_command in ("plan", "apply") and args.subpartition:
        print(
            "SQL Server has no subpartitioning; --subpartition is not supported",
            file=out,
        )
        return shared.EXIT_USAGE
    if args.partition_command in _EXTRA_HANDLERS:
        return _run_extra(args, out)
    try:
        return shared.run(args, _ADAPTER, out=out)
    except ValueError as error:
        print(f"invalid argument: {error}", file=out)
        return shared.EXIT_USAGE


def handle(args: argparse.Namespace) -> None:
    """CLI entry point: run the command and exit non-zero on a non-zero code."""
    code = run(args)
    if code:
        raise SystemExit(code)
