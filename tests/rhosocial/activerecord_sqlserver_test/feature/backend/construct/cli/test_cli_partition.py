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


# --- plan/apply coverage, one entry per operation the dialect really implements ---

#: The operations SQL Server answers with a partition suggestion protocol.
#: Every other ``PartitionOperation`` is a structural skip the shared CLI
#: reports as ``structurally absent``.
AUDITED_OPERATIONS = frozenset(
    {
        shared.PartitionOperation.BUILD,
        shared.PartitionOperation.ADD,
        shared.PartitionOperation.DROP,
        shared.PartitionOperation.EXCHANGE,
        shared.PartitionOperation.MERGE,
        shared.PartitionOperation.RETENTION,
        shared.PartitionOperation.SPLIT,
        shared.PartitionOperation.REMOVE_PARTITIONING,
        shared.PartitionOperation.TABLE_DROP,
    }
)


def test_the_audited_operations_are_what_the_dialect_implements():
    dialect = SQLServerDialect((16, 0, 0))
    implemented = {
        operation
        for operation in shared.PartitionOperation
        if isinstance(dialect, shared._protocol(operation))
    }
    assert implemented == AUDITED_OPERATIONS
    assert len(shared.PartitionOperation) == 26


#: (operation, argv tail, SQL fragments the chain must render) for a valued plan.
VALUED_PLANS = [
    (
        "build",
        [
            "--op",
            "build",
            "--strategy",
            "RANGE",
            "--definition",
            "function=pf_events; data_type=DATE; boundaries=2026-01-01,2026-02-01; "
            "scheme=ps_events; filegroups=PRIMARY",
            "--key",
            "id",
        ],
        (
            "CREATE PARTITION FUNCTION [pf_events] (DATE)",
            "CREATE PARTITION SCHEME [ps_events] AS PARTITION [pf_events] TO ([PRIMARY])",
            " ON [ps_events] ([id])",
        ),
    ),
    (
        "add",
        [
            "--op",
            "add",
            "--strategy",
            "RANGE",
            "--definition",
            "function=pf_events; scheme=ps_events; filegroups=PRIMARY; boundary=2026-03-01",
        ],
        (
            "ALTER PARTITION SCHEME [ps_events] NEXT USED [PRIMARY]",
            "ALTER PARTITION FUNCTION [pf_events] () SPLIT RANGE ('2026-03-01')",
        ),
    ),
    (
        "drop",
        [
            "--op",
            "drop",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events",
            "--name",
            "2026-01-01",
        ],
        ("ALTER PARTITION FUNCTION [pf_events] () MERGE RANGE ('2026-01-01')",),
    ),
    (
        "exchange",
        [
            "--op",
            "exchange",
            "--strategy",
            "RANGE",
            "--plan-field",
            "table=events; source_partition=2; target_partition=3",
            "--target-table",
            "events_archive",
        ],
        ("ALTER TABLE [events] SWITCH PARTITION 2 TO [events_archive] PARTITION 3",),
    ),
    (
        "merge",
        [
            "--op",
            "merge",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events",
            "--source",
            "2026-01-01",
        ],
        ("ALTER PARTITION FUNCTION [pf_events] () MERGE RANGE ('2026-01-01')",),
    ),
    (
        "retention",
        [
            "--op",
            "retention",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events; data_type=DATE; boundaries=2026-01-01,2026-06-01",
            "--cutoff",
            "2026-03-01",
        ],
        ("ALTER PARTITION FUNCTION [pf_events] () MERGE RANGE ('2026-01-01')",),
    ),
    (
        "split",
        [
            "--op",
            "split",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events; scheme=ps_events; filegroups=PRIMARY",
            "--source",
            "2026-03-01",
        ],
        (
            "ALTER PARTITION SCHEME [ps_events] NEXT USED [PRIMARY]",
            "ALTER PARTITION FUNCTION [pf_events] () SPLIT RANGE ('2026-03-01')",
        ),
    ),
    (
        "table_drop",
        ["--op", "table_drop"],
        ("DROP TABLE [events]",),
    ),
]


@pytest.mark.parametrize(
    "operation, argv, fragments", VALUED_PLANS, ids=[row[0] for row in VALUED_PLANS]
)
def test_every_supported_operation_plans_a_valued_chain(operation, argv, fragments):
    code, output = run_cli(["partition", "plan", "--table", "events", *argv])

    assert code == shared.EXIT_ACTION
    assert output.splitlines()[0] == f"{operation}: satisfied / valued"
    for fragment in fragments:
        assert f"SQL: {fragment}" in output


#: (operation, argv tail) for a refused plan of every supported operation.
REFUSED_PLANS = [
    ("build", ["--op", "build", "--strategy", "RANGE"]),
    ("add", ["--op", "add", "--strategy", "RANGE"]),
    ("drop", ["--op", "drop", "--strategy", "RANGE"]),
    (
        "exchange",
        ["--op", "exchange", "--strategy", "RANGE", "--plan-field", "table=events"],
    ),
    ("merge", ["--op", "merge", "--strategy", "RANGE"]),
    ("retention", ["--op", "retention", "--strategy", "RANGE"]),
    ("split", ["--op", "split", "--strategy", "RANGE"]),
    ("remove_partitioning", ["--op", "remove_partitioning", "--strategy", "RANGE"]),
]


@pytest.mark.parametrize("operation, argv", REFUSED_PLANS, ids=[row[0] for row in REFUSED_PLANS])
def test_every_supported_operation_can_refuse_with_an_alternative(operation, argv):
    code, output = run_cli(["partition", "plan", "--table", "events", *argv])

    assert code == shared.EXIT_REFUSED
    assert output.splitlines()[0] == f"{operation}: refused / absent"
    assert "  alternatives: " in output


def test_remove_partitioning_offers_rebuild():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "remove_partitioning",
            "--strategy",
            "RANGE",
        ]
    )

    assert code == shared.EXIT_REFUSED
    assert "alternatives: rebuild" in output


def test_a_non_range_strategy_is_refused():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "add",
            "--strategy",
            "HASH",
            "--definition",
            "function=pf_events; boundary=2026-01-01",
        ]
    )

    assert code == shared.EXIT_REFUSED
    assert "no partition mechanism for strategies other than RANGE" in output


#: (operation, argv tail) for a satisfied answer that needs no statement.
NO_ACTION_PLANS = [
    (
        "drop",
        [
            "--op",
            "drop",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events",
        ],
    ),
    (
        "retention",
        [
            "--op",
            "retention",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events; data_type=DATE; boundaries=2026-06-01,2026-07-01",
            "--cutoff",
            "2025-01-01",
        ],
    ),
]


@pytest.mark.parametrize(
    "operation, argv", NO_ACTION_PLANS, ids=[row[0] for row in NO_ACTION_PLANS]
)
def test_a_supported_operation_with_nothing_to_do_reports_no_action(operation, argv):
    code, output = run_cli(["partition", "plan", "--table", "events", *argv])

    assert code == shared.EXIT_NO_ACTION
    assert output.splitlines()[0] == f"{operation}: satisfied / absent"
    assert "SQL:" not in output


def test_json_plan_keeps_a_refusals_envelope():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "remove_partitioning",
            "--strategy",
            "RANGE",
            "--format",
            "json",
        ]
    )

    assert code == shared.EXIT_REFUSED
    payload = json.loads(output)
    assert payload["operation"] == "remove_partitioning"
    assert payload["status"] == "refused"
    assert payload["state"] == "absent"
    assert payload["sql"] == []
    assert payload["alternatives"] == ["rebuild"]


def test_json_plan_keeps_a_no_action_envelope():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "drop",
            "--strategy",
            "RANGE",
            "--plan-field",
            "function=pf_events",
            "--format",
            "json",
        ]
    )

    assert code == shared.EXIT_NO_ACTION
    payload = json.loads(output)
    assert payload["operation"] == "drop"
    assert payload["status"] == "satisfied"
    assert payload["state"] == "absent"
    assert payload["sql"] == []


def test_json_plan_keeps_the_absent_operation_envelope():
    code, output = run_cli(
        [
            "partition",
            "plan",
            "--table",
            "events",
            "--op",
            "coalesce",
            "--strategy",
            "RANGE",
            "--format",
            "json",
        ]
    )

    assert code == shared.EXIT_ABSENT
    assert json.loads(output) == {
        "operation": "coalesce",
        "table": "events",
        "implemented": False,
    }


def test_apply_executes_a_valued_chain(backend):
    code, output = run_cli(
        [
            "partition",
            "apply",
            "--table",
            "events",
            "--op",
            "add",
            "--strategy",
            "RANGE",
            "--definition",
            "function=pf_events; scheme=ps_events; filegroups=PRIMARY; " "boundary=2026-03-01",
            "--yes",
        ]
    )

    assert code == shared.EXIT_ACTION
    assert [sql for sql, _params in backend.executed] == [
        "ALTER PARTITION SCHEME [ps_events] NEXT USED [PRIMARY]",
        "ALTER PARTITION FUNCTION [pf_events] () SPLIT RANGE ('2026-03-01')",
    ]
    assert "applied: partitions before=[] after=[]" in output


def test_apply_json_records_the_chain_result(backend):
    code, output = run_cli(
        [
            "partition",
            "apply",
            "--table",
            "events",
            "--op",
            "table_drop",
            "--strategy",
            "RANGE",
            "--yes",
            "--format",
            "json",
        ]
    )

    assert code == shared.EXIT_ACTION
    payload = json.loads(output)
    assert payload["applied"] is True
    assert payload["partitions_before"] == []
    assert payload["partitions_after"] == []
    assert [sql for sql, _params in backend.executed] == ["DROP TABLE [events]"]


def test_apply_of_a_non_valued_answer_executes_nothing(backend):
    code, output = run_cli(
        [
            "partition",
            "apply",
            "--table",
            "events",
            "--op",
            "remove_partitioning",
            "--strategy",
            "RANGE",
            "--yes",
        ]
    )

    assert code == shared.EXIT_REFUSED
    assert backend.executed == []
    assert output.splitlines()[0] == "remove_partitioning: refused / absent"
