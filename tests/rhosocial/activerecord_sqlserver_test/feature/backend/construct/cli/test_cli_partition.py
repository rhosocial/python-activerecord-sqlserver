# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/cli/test_cli_partition.py
"""Offline tests for the SQL Server ``partition`` backend CLI.

The shared Backend CLI owns the verbs; this backend supplies the adapter and
the vendor verbs. ``open_backend`` is the only seam that would connect, so it
is replaced with a fake carrying a real ``SQLServerDialect``: rendering,
capability probes and suggestion decisions all run for real, and nothing
touches a server.
"""

import argparse
import io
import json
from types import SimpleNamespace

import pytest
from rhosocial.activerecord.backend.cli import partition as shared

from rhosocial.activerecord.backend.impl.sqlserver.cli import partition as partition_mod
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


class FakeIntrospector:
    """No live catalogue: ``_read_state`` must fall back to the request."""

    def clear_cache(self):
        pass

    def get_partition_state(self, table_name, schema=None):
        raise LookupError("no live catalogue")


class FakeBackend:
    """Minimal backend: a real dialect, a recording execute and a fake catalogue."""

    def __init__(self, dialect):
        self.dialect = dialect
        self.introspector = FakeIntrospector()
        self.executed = []
        self.disconnected = False
        self.query_rows = []

    def introspect_and_adapt(self):
        pass

    def execute(self, sql, params=None, **kwargs):
        self.executed.append((sql, params))
        return SimpleNamespace(data=list(self.query_rows))

    def disconnect(self):
        self.disconnected = True


@pytest.fixture
def backend():
    return FakeBackend(SQLServerDialect((16, 0, 0)))


@pytest.fixture(autouse=True)
def _offline(monkeypatch, backend):
    monkeypatch.setattr(
        partition_mod.SQLServerPartitionCliAdapter,
        "open_backend",
        lambda self, args: backend,
    )
    return backend


def make_parser():
    root = argparse.ArgumentParser()
    sub = root.add_subparsers(dest="command", required=True)
    partition_mod.create_parser(sub)
    return root


def run_cli(argv):
    args = make_parser().parse_args(argv)
    out = io.StringIO()
    code = partition_mod.run(args, out=out)
    return code, out.getvalue()


def test_parser_registers_partition():
    args = make_parser().parse_args(["partition", "status"])
    assert args.command == "partition"
    assert args.partition_command == "status"


@pytest.mark.parametrize(
    "argv",
    [
        [
            "partition",
            "function-create",
            "--name",
            "pf",
            "--data-type",
            "DATE",
            "--boundary",
            "2026-01-01",
        ],
        ["partition", "function-drop", "--name", "pf"],
        ["partition", "function-list"],
        [
            "partition",
            "scheme-create",
            "--name",
            "ps",
            "--function",
            "pf",
            "--filegroup",
            "PRIMARY",
        ],
        ["partition", "scheme-drop", "--name", "ps"],
        ["partition", "scheme-list"],
        ["partition", "next-used", "--scheme", "ps", "--filegroup", "PRIMARY"],
        ["partition", "table-list"],
        ["partition", "range", "--table", "events"],
        [
            "partition",
            "boundary",
            "--function",
            "pf",
            "--data-type",
            "DATE",
            "--boundary",
            "2026-01-01",
        ],
    ],
)
def test_parser_registers_vendor_verbs(argv):
    args = make_parser().parse_args(argv)
    assert args.command == "partition"
    assert args.partition_command == argv[1]


def test_status_lists_every_operation():
    code, output = run_cli(["partition", "status"])
    assert code == shared.EXIT_ACTION
    for operation in shared.PartitionOperation:
        assert operation.value in output


def test_a_valued_plan_renders_its_sql():
    code, output = run_cli(
        ["partition", "plan", "--table", "events", "--op", "table_drop", "--strategy", "RANGE"]
    )
    assert code == shared.EXIT_ACTION
    assert "DROP TABLE" in output


def test_a_structurally_absent_plan():
    code, output = run_cli(
        ["partition", "plan", "--table", "events", "--op", "coalesce", "--strategy", "RANGE"]
    )
    assert code == shared.EXIT_ABSENT
    assert "structurally absent" in output


def test_json_plan_keeps_the_common_envelope():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "table_drop",
            "--strategy",
            "RANGE",
            "--format",
            "json",
        ]
    )
    assert code == shared.EXIT_ACTION
    payload = json.loads(output)
    assert payload["operation"] == "table_drop"
    assert payload["table"] == "events"
    assert payload["implemented"] is True
    assert payload["sql"][0]["sql"].startswith("DROP TABLE")


def test_apply_without_confirmation_executes_nothing(backend):
    code, output = run_cli(
        ["partition", "apply", "--table", "events", "--op", "table_drop", "--strategy", "RANGE"]
    )
    assert code == shared.EXIT_USAGE
    assert "pass --yes" in output
    assert backend.executed == []


def test_definition_plan_uses_the_vendor_plan_shape():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "add",
            "--strategy",
            "RANGE",
            "--definition",
            "function=pf_events; boundary=2026-03-01",
        ]
    )
    assert code == shared.EXIT_ACTION
    assert "SPLIT RANGE" in output


def test_function_create_without_confirmation_executes_nothing(backend):
    code, output = run_cli(
        [
            "partition",
            "function-create",
            "--name",
            "pf_events",
            "--data-type",
            "DATE",
            "--boundary",
            "2026-01-01",
        ]
    )
    assert code == shared.EXIT_USAGE
    assert "CREATE PARTITION FUNCTION" in output
    assert backend.executed == []


def test_function_create_with_confirmation_executes(backend):
    code, output = run_cli(
        [
            "partition",
            "function-create",
            "--name",
            "pf_events",
            "--data-type",
            "DATE",
            "--boundary",
            "2026-01-01",
            "--yes",
        ]
    )
    assert code == shared.EXIT_ACTION
    assert "applied" in output
    assert backend.executed[0][0].startswith("CREATE PARTITION FUNCTION")


def test_boundary_query_json(backend):
    backend.query_rows = [{"boundary_exists": 1}]
    code, output = run_cli(
        [
            "partition",
            "boundary",
            "--function",
            "pf_events",
            "--data-type",
            "DATE",
            "--boundary",
            "2026-01-01",
            "--format",
            "json",
        ]
    )
    assert code == shared.EXIT_ACTION
    payload = json.loads(output)
    assert payload["exists"] is True
    assert payload["function"] == "pf_events"


def test_subpartition_is_refused():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "add",
            "--strategy",
            "RANGE",
            "--subpartition",
            "RANGE:id:4",
        ]
    )
    assert code == shared.EXIT_USAGE
    assert "no subpartitioning" in output


def test_async_is_refused():
    code, output = run_cli(["partition", "status", "--async"])
    assert code == shared.EXIT_USAGE
    assert "--async" in output


def test_partition_records_normalise_catalogue_rows():
    records = partition_mod._partition_records(
        [
            {
                "partition_number": 2,
                "low_boundary": "2026-01-01",
                "high_boundary": "2026-02-01",
                "row_count": 7,
                "used_page_count": 3,
            }
        ]
    )

    assert records == [
        {
            "partition_name": "2",
            "partition_method": "RANGE",
            "bound": {"lower": "2026-01-01", "upper": "2026-02-01"},
            "lower": "2026-01-01",
            "upper": "2026-02-01",
            "values": [],
            "row_count": 7,
            "size_bytes": 3 * 8192,
        }
    ]


def test_range_listing_renders_the_shared_partition_view():
    out = io.StringIO()
    code = partition_mod._render_partition_rows(
        [
            {
                "partition_number": 1,
                "low_boundary": None,
                "high_boundary": "2026-01-01",
                "row_count": 2,
                "used_page_count": 1,
            }
        ],
        out,
    )

    assert code == shared.EXIT_ACTION
    assert "1" in out.getvalue()
