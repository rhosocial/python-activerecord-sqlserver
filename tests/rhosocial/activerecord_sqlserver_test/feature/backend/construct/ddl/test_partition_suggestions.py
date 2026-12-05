# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_partition_suggestions.py
"""Offline contract tests for the 8 SQL Server partition suggestion methods.

No server is needed: the dialect's own formatters render each suggestion's
expression chain, so these tests verify both the tri-state shape and that the
returned nodes are real SQL Server expressions rather than hand-built SQL.
SQL Server's answers must stay faithful to its three-tier model: SPLIT RANGE
adds a boundary, MERGE RANGE removes one (there is no DROP PARTITION), and the
scaffolding drops happen in dependency order.
"""

import dataclasses
import importlib
import sys
from datetime import date, datetime
from decimal import Decimal

import pytest
from rhosocial.activerecord.backend.expression import Column
from rhosocial.activerecord.backend.expression.statements import (
    PartitionByHashClause,
    PartitionByListClause,
    PartitionByRangeClause,
)
from rhosocial.activerecord.backend.suggestion import (
    PartitionAddSuggestion,
    PartitionBuildSuggestion,
    PartitionDropSuggestion,
    PartitionFallback,
    PartitionMergeSuggestion,
    PartitionProperty,
    PartitionRequest,
    PartitionRetentionSuggestion,
    PartitionSplitSuggestion,
    PartitionStrategy,
    PartitionTableAlterSuggestion,
    PartitionTableDropSuggestion,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionAddSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionTableAlterSuggestionSupport,
    PartitionTableDropSuggestionSupport,
)

from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.impl.sqlserver.expression.query_parts.partition import (
    SQLServerDropPartitionFunctionExpression,
    SQLServerDropPartitionSchemeExpression,
    SQLServerPartitionByRangeClause,
    SQLServerPartitionFunctionExpression,
    SQLServerPartitionFunctionMergeExpression,
    SQLServerPartitionFunctionSplitExpression,
    SQLServerPartitionSchemeExpression,
    SQLServerPartitionSchemeNextUsedExpression,
)
from rhosocial.activerecord.backend.impl.sqlserver.partition import SQLServerPartitionPlan

PROTOCOLS = (
    ("build", PartitionBuildSuggestionSupport, PartitionBuildSuggestion),
    ("table_drop", PartitionTableDropSuggestionSupport, PartitionTableDropSuggestion),
    ("table_alter", PartitionTableAlterSuggestionSupport, PartitionTableAlterSuggestion),
    ("add", PartitionAddSuggestionSupport, PartitionAddSuggestion),
    ("drop", PartitionDropSuggestionSupport, PartitionDropSuggestion),
    ("split", PartitionSplitSuggestionSupport, PartitionSplitSuggestion),
    ("merge", PartitionMergeSuggestionSupport, PartitionMergeSuggestion),
    ("retention", PartitionRetentionSuggestionSupport, PartitionRetentionSuggestion),
)

#: The plan properties each suggestion reads, and therefore reports on. Only
#: these are requested: an unrequested property must never appear in an answer.
#: The names are vocabulary members, so an answer cannot invent a property the
#: request never named.
REQUESTED_PROPERTIES = {
    "build": (
        PartitionProperty.STRATEGY,
        PartitionProperty.KEYS,
        PartitionProperty.DEFINITIONS,
    ),
    "table_drop": (PartitionProperty.TABLE,),
    "table_alter": (PartitionProperty.TABLE, PartitionProperty.STRATEGY),
    "add": (PartitionProperty.TABLE, PartitionProperty.DEFINITIONS),
    "drop": (PartitionProperty.TABLE, PartitionProperty.NAMES),
    "split": (PartitionProperty.TABLE, PartitionProperty.SOURCE, PartitionProperty.TARGET),
    "merge": (PartitionProperty.STRATEGY,),
    "retention": (
        PartitionProperty.STRATEGY,
        PartitionProperty.CUTOFF,
        PartitionProperty.DEFINITIONS,
        PartitionProperty.TABLE,
    ),
}

_REQUEST_FACTORIES = {
    "build": PartitionRequest.for_build,
    "add": PartitionRequest.for_add,
    "drop": PartitionRequest.for_drop,
    "split": PartitionRequest.for_split,
    "merge": PartitionRequest.for_merge,
    "retention": PartitionRequest.for_retention,
    "table_alter": PartitionRequest.for_table_alter,
    "table_drop": PartitionRequest.for_table_drop,
}


def _suggestion_source(name):
    """Locate the per-file module and mixin for one partition suggestion."""
    title = "".join(part.capitalize() for part in name.split("_"))
    return f"partition_{name}_suggestion", f"SQLServerPartition{title}SuggestionMixin"


@pytest.fixture
def dialect():
    return SQLServerDialect((16, 0, 0))


def _plan(**overrides):
    values = {
        "function": "pf_logs",
        "data_type": "DATE",
        "boundaries": (date(2026, 1, 1), date(2026, 2, 1)),
        "scheme": "ps_logs",
        "all_filegroup": "PRIMARY",
    }
    values.update(overrides)
    return SQLServerPartitionPlan(**values)


def _sql(operations):
    return " ".join(expr.to_sql()[0] for expr in operations)


def _strategy(dialect, word="RANGE"):
    """The strategy clause a suggestion takes, for one partitioning word."""
    keys = [Column(dialect, "created_at")]
    return {
        "RANGE": PartitionByRangeClause,
        "LIST": PartitionByListClause,
        "HASH": PartitionByHashClause,
    }[word](dialect, keys)


def _request(intent, strategy, plan=None, *, requested=None, **fields):
    """Build the explicit request for one lifecycle point.

    SQL Server's owner-agnostic layout (function, type, boundaries, scheme,
    filegroups) is not expressible in the generic scalar fields. The builders
    therefore carry it as the request's single ``definitions`` entry for the
    verbs that expose that field, and in ``table`` for the rest -- SQL Server's
    plan carries no table name, so nothing is lost there.
    """
    if requested is None:
        requested = REQUESTED_PROPERTIES[intent]
    if plan is not None:
        if intent in ("build", "add"):
            fields.setdefault("definitions", (plan,))
        else:
            fields.setdefault("table", plan)
    return _REQUEST_FACTORIES[intent](strategy, requested=requested, **fields)


def test_dialect_satisfies_all_eight_protocols(dialect):
    for _name, protocol, _dataclass in PROTOCOLS:
        assert isinstance(dialect, protocol)


def test_suggestion_values_are_frozen_dataclasses(dialect):
    for name, _protocol, cls in PROTOCOLS:
        suggestion = getattr(dialect, f"suggest_partition_{name}")(
            _request(name, _strategy(dialect))
        )
        assert isinstance(suggestion, cls)
        assert dataclasses.is_dataclass(suggestion)
        with pytest.raises(dataclasses.FrozenInstanceError):
            suggestion.operations = False


def test_build_returns_three_tier_chain(dialect):
    plan = _plan()
    suggestion = dialect.suggest_partition_build(_request("build", _strategy(dialect), plan))
    assert len(suggestion.operations) == 2
    assert isinstance(suggestion.operations[0], SQLServerPartitionFunctionExpression)
    assert isinstance(suggestion.operations[1], SQLServerPartitionSchemeExpression)
    sql = _sql(suggestion.operations)
    assert "CREATE PARTITION FUNCTION [pf_logs] (DATE) AS RANGE RIGHT" in sql
    assert "CREATE PARTITION SCHEME [ps_logs] AS PARTITION [pf_logs] ALL TO ([PRIMARY])" in sql

    with_keys = dialect.suggest_partition_build(
        _request("build", _strategy(dialect), plan, keys=["created_at"])
    )
    assert len(with_keys.operations) == 3
    assert isinstance(with_keys.operations[2], SQLServerPartitionByRangeClause)
    assert "ON [ps_logs] ([created_at])" in _sql(with_keys.operations)

    left = dialect.suggest_partition_build(
        _request(
            "build",
            _strategy(dialect),
            {"function": "pf", "data_type": "INT", "boundaries": (1, 2), "range_direction": "LEFT"},
        )
    )
    assert "AS RANGE LEFT FOR VALUES (1, 2)" in _sql(left.operations)


def test_build_refuses_a_composite_partition_key(dialect):
    """A partition function takes one column; a key tuple is refused, not rendered.

    SQL Server rejects ``CREATE PARTITION FUNCTION ... (<a>, <b>)`` and a table
    ``ON <scheme> (<a>, <b>)``, so the answer is ``False`` with a reason naming
    the single-column limit, and ``keys`` is reported unhonoured.
    """
    suggestion = dialect.suggest_partition_build(
        _request("build", _strategy(dialect), _plan(), keys=["created_at", "region"])
    )
    assert suggestion.operations is False
    assert "one column" in suggestion.reason
    reports = {report.name: report for report in suggestion.property_reports}
    assert reports[PartitionProperty.KEYS].honoured is False
    assert "one column" in reports[PartitionProperty.KEYS].reason

    # The single-key build still returns its three-tier chain: the refusal is
    # the composite form, not the ON clause itself.
    single = dialect.suggest_partition_build(
        _request("build", _strategy(dialect), _plan(), keys=["created_at"])
    )
    assert isinstance(single.operations, tuple)
    assert "ON [ps_logs] ([created_at])" in _sql(single.operations)


def test_build_declines_unsupported_strategies_and_incomplete_plans(dialect):
    """A non-RANGE word refuses, whether it arrives as a clause or as a member.

    ``RANGE COLUMNS`` is the member spelling MySQL uses: the word is in the
    shared vocabulary, and SQL Server still refuses it.
    """
    for strategy in (
        _strategy(dialect, "LIST"),
        _strategy(dialect, "HASH"),
        PartitionStrategy.RANGE_COLUMNS,
    ):
        assert (
            dialect.suggest_partition_build(_request("build", strategy, _plan())).operations
            is False
        )
    assert (
        dialect.suggest_partition_build(_request("build", _strategy(dialect))).operations is False
    )
    assert (
        dialect.suggest_partition_build(
            _request(
                "build",
                _strategy(dialect),
                {"function": "pf", "data_type": "DATE", "boundaries": ()},
            )
        ).operations
        is False
    )


def test_table_drop_drops_scheme_then_function(dialect):
    suggestion = dialect.suggest_partition_table_drop(
        _request("table_drop", _strategy(dialect), _plan())
    )
    assert isinstance(suggestion.operations[0], SQLServerDropPartitionSchemeExpression)
    assert isinstance(suggestion.operations[1], SQLServerDropPartitionFunctionExpression)
    sql = _sql(suggestion.operations)
    assert sql == "DROP PARTITION SCHEME [ps_logs] DROP PARTITION FUNCTION [pf_logs]"
    assert "DROP TABLE" not in sql
    assert (
        dialect.suggest_partition_table_drop(_request("table_drop", _strategy(dialect))).operations
        is False
    )


def test_table_alter_has_no_in_place_mechanism(dialect):
    for strategy in (
        _strategy(dialect),
        _strategy(dialect, "LIST"),
        _strategy(dialect, "HASH"),
    ):
        assert (
            dialect.suggest_partition_table_alter(
                _request("table_alter", strategy, _plan())
            ).operations
            is False
        )


def test_add_is_next_used_then_split_range(dialect):
    plan = {**_plan().__dict__, "boundary": date(2026, 3, 1)}
    suggestion = dialect.suggest_partition_add(_request("add", _strategy(dialect), plan))
    assert isinstance(suggestion.operations[0], SQLServerPartitionSchemeNextUsedExpression)
    assert isinstance(suggestion.operations[1], SQLServerPartitionFunctionSplitExpression)
    sql = _sql(suggestion.operations)
    assert "ALTER PARTITION SCHEME [ps_logs] NEXT USED [PRIMARY]" in sql
    assert "ALTER PARTITION FUNCTION [pf_logs] () SPLIT RANGE ('2026-03-01')" in sql
    assert "ADD PARTITION" not in sql
    assert (
        dialect.suggest_partition_add(_request("add", _strategy(dialect, "HASH"), plan)).operations
        is False
    )
    assert dialect.suggest_partition_add(_request("add", _strategy(dialect))).operations is False


def test_drop_is_merge_range_not_drop_partition(dialect):
    suggestion = dialect.suggest_partition_drop(_request("drop", _strategy(dialect), _plan()))
    assert isinstance(suggestion.operations[0], SQLServerPartitionFunctionMergeExpression)
    sql = _sql(suggestion.operations)
    assert "ALTER PARTITION FUNCTION [pf_logs] () MERGE RANGE ('2026-01-01')" in sql
    assert "DROP PARTITION" not in sql
    assert (
        dialect.suggest_partition_drop(
            _request("drop", _strategy(dialect), {"function": "pf"})
        ).operations
        is None
    )
    assert (
        dialect.suggest_partition_drop(
            _request("drop", _strategy(dialect, "LIST"), _plan())
        ).operations
        is False
    )


def test_split_is_next_used_then_split_range(dialect):
    plan = {**_plan().__dict__, "boundary": date(2026, 1, 15)}
    suggestion = dialect.suggest_partition_split(_request("split", _strategy(dialect), plan))
    assert isinstance(suggestion.operations[0], SQLServerPartitionSchemeNextUsedExpression)
    assert isinstance(suggestion.operations[1], SQLServerPartitionFunctionSplitExpression)
    assert "SPLIT RANGE ('2026-01-15')" in _sql(suggestion.operations)
    assert (
        dialect.suggest_partition_split(
            _request("split", _strategy(dialect, "HASH"), plan)
        ).operations
        is False
    )


def test_merge_is_merge_range(dialect):
    suggestion = dialect.suggest_partition_merge(_request("merge", _strategy(dialect), _plan()))
    assert isinstance(suggestion.operations[0], SQLServerPartitionFunctionMergeExpression)
    assert "MERGE RANGE ('2026-01-01')" in _sql(suggestion.operations)
    assert (
        dialect.suggest_partition_merge(
            _request("merge", _strategy(dialect), {"function": "pf"})
        ).operations
        is False
    )


def test_retention_merges_boundaries_at_or_before_cutoff(dialect):
    plan = {
        "function": "pf_logs",
        "data_type": "DATE",
        "boundaries": (date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)),
    }
    suggestion = dialect.suggest_partition_retention(
        _request("retention", _strategy(dialect), plan, cutoff=date(2026, 2, 1))
    )
    assert len(suggestion.operations) == 2
    assert all(
        isinstance(operation, SQLServerPartitionFunctionMergeExpression)
        for operation in suggestion.operations
    )
    sql = _sql(suggestion.operations)
    assert "MERGE RANGE ('2026-01-01')" in sql
    assert "MERGE RANGE ('2026-02-01')" in sql
    assert "MERGE RANGE ('2026-03-01')" not in sql
    assert "DROP PARTITION" not in sql

    nothing = dialect.suggest_partition_retention(
        _request("retention", _strategy(dialect), plan, cutoff=date(2025, 12, 31))
    )
    assert nothing.operations is None
    assert (
        dialect.suggest_partition_retention(
            _request("retention", _strategy(dialect), plan)
        ).operations
        is False
    )
    assert (
        dialect.suggest_partition_retention(
            _request("retention", _strategy(dialect, "LIST"), plan, cutoff=date(2026, 2, 1))
        ).operations
        is False
    )


def test_retention_handles_numeric_and_datetime_boundaries(dialect):
    numeric = dialect.suggest_partition_retention(
        _request(
            "retention",
            _strategy(dialect),
            {
                "function": "pf_amount",
                "data_type": "DECIMAL(10, 2)",
                "boundaries": (Decimal("10.5"), Decimal("20.5"), Decimal("30.5")),
            },
            cutoff="20.5",
        )
    )
    assert len(numeric.operations) == 2

    stamp = dialect.suggest_partition_retention(
        _request(
            "retention",
            _strategy(dialect),
            {
                "function": "pf_events",
                "data_type": "DATETIME2",
                "boundaries": (datetime(2026, 1, 1), datetime(2026, 3, 1)),
            },
            cutoff=datetime(2026, 2, 1),
        )
    )
    assert len(stamp.operations) == 1
    assert "MERGE RANGE ('2026-01-01 00:00:00')" in _sql(stamp.operations)


def test_old_version_declines_mutating_chains():
    old = SQLServerDialect((9, 0, 0))
    for name in ("add", "drop", "split", "merge", "retention"):
        suggestion = getattr(old, f"suggest_partition_{name}")(
            _request(name, _strategy(old), _plan())
        )
        assert suggestion.operations is False


def test_every_answer_reports_exactly_the_requested_properties(dialect):
    """Each answer covers its own request and never invents another property."""
    for name, requested in REQUESTED_PROPERTIES.items():
        for plan in (_plan(), None, {}):
            suggestion = getattr(dialect, f"suggest_partition_{name}")(
                _request(name, _strategy(dialect), plan)
            )
            names = [report.name for report in suggestion.property_reports]
            assert names == list(requested)
            for report in suggestion.property_reports:
                if report.honoured:
                    assert report.reason == ""


def test_a_complete_plan_is_honoured(dialect):
    """Every requested property is honoured when the plan supplies all of them."""
    plan = {
        **_plan().__dict__,
        "keys": ["created_at"],
        "boundary": date(2026, 3, 1),
    }
    for name in ("build", "add", "drop", "split", "merge", "retention", "table_drop"):
        fields = {}
        if name == "build":
            fields["keys"] = ["created_at"]
        if name == "retention":
            fields["cutoff"] = date(2026, 2, 1)
        suggestion = getattr(dialect, f"suggest_partition_{name}")(
            _request(name, _strategy(dialect), plan, **fields)
        )
        assert suggestion.operations not in (False, None)
        assert suggestion.reason == ""
        assert all(report.honoured for report in suggestion.property_reports)


def test_refusals_carry_a_reason_for_the_answer_and_each_missing_property(dialect):
    """An explicit ``False`` always explains itself, and so does every gap."""
    for name in REQUESTED_PROPERTIES:
        for word, plan in (("RANGE", None), ("LIST", _plan())):
            suggestion = getattr(dialect, f"suggest_partition_{name}")(
                _request(name, _strategy(dialect, word), plan)
            )
            assert suggestion.operations is False
            assert suggestion.reason
            assert all(
                report.reason for report in suggestion.property_reports if not report.honoured
            )


def test_absent_properties_are_reported_unhonoured_with_a_reason(dialect):
    """A property the plan never supplies is reported, never silently omitted."""
    for name, requested in REQUESTED_PROPERTIES.items():
        suggestion = getattr(dialect, f"suggest_partition_{name}")(
            _request(name, _strategy(dialect))
        )
        reports = {report.name: report for report in suggestion.property_reports}
        assert set(reports) == set(requested)
        for property_name in requested:
            if property_name == PartitionProperty.STRATEGY and name != "table_alter":
                assert reports[property_name].honoured is True
            else:
                assert reports[property_name].honoured is False
                assert reports[property_name].reason


def test_table_alter_names_its_only_alternative(dialect):
    """The refusal points at rebuilding; no other answer invents one."""
    suggestion = dialect.suggest_partition_table_alter(
        _request("table_alter", _strategy(dialect), _plan())
    )
    assert suggestion.operations is False
    assert suggestion.reason
    assert suggestion.alternatives == (PartitionFallback.REBUILD,)
    # The kind is a vocabulary member; the prose that used to spell it out
    # moved into the reason, which still names what a rebuild would do.
    assert isinstance(suggestion.alternatives[0], PartitionFallback)
    assert "drop and recreate the partition function and scheme" in suggestion.reason

    for name in ("build", "add", "drop", "split", "merge", "retention", "table_drop"):
        refused = getattr(dialect, f"suggest_partition_{name}")(
            _request(name, _strategy(dialect, "LIST"), _plan())
        )
        assert refused.operations is False
        assert refused.alternatives == ()


def test_drop_accepts_an_explicit_partition_name(dialect):
    """A drop names the boundary directly; the layout still comes from the plan."""
    plan = {**_plan().__dict__, "boundaries": ()}
    suggestion = dialect.suggest_partition_drop(
        _request("drop", _strategy(dialect), plan, names=(date(2026, 1, 15),))
    )
    assert "MERGE RANGE ('2026-01-15')" in _sql(suggestion.operations)


def test_suggestion_mixin_imports_with_maintenance_blocked(monkeypatch):
    """The per-file suggestion modules must not import a maintenance/report module.

    Blocking those names in ``sys.modules`` while (re)importing each module and
    exercising its method proves every mixin is self-contained. This holds both
    before and after the maintenance protocol is retired.
    """
    for suffix in ("partition.maintenance", "partition.report"):
        name = f"rhosocial.activerecord.backend.impl.sqlserver.{suffix}"
        monkeypatch.setitem(sys.modules, name, None)

    # Call the freshly imported mixins' methods unbound on a real dialect, so
    # the expression nodes get a valid dialect for rendering.
    dialect = SQLServerDialect((16, 0, 0))
    plan = {**_plan().__dict__, "boundary": date(2026, 3, 1), "cutoff": date(2026, 2, 1)}
    for name, _protocol, cls in PROTOCOLS:
        module_name, mixin_name = _suggestion_source(name)
        full_name = "rhosocial.activerecord.backend.impl.sqlserver.suggestion." + module_name
        monkeypatch.delitem(sys.modules, full_name, raising=False)
        module = importlib.import_module(full_name)
        mixin = getattr(module, mixin_name)
        method = getattr(mixin, f"suggest_partition_{name}")
        suggestion = method(dialect, _request(name, _strategy(dialect), plan))
        assert isinstance(suggestion, cls)
        assert dataclasses.is_dataclass(suggestion)
