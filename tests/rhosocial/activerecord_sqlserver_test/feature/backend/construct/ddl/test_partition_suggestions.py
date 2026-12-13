# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_partition_suggestions.py
"""SQL Server's per-operation partition suggestion contracts.

The implemented surface comes from the dialect's own protocols, and the
operations SQL Server offers are pinned so an accidental extra protocol is
caught. A point is either absent (no method, resolution says
``implemented=False``) or answered with its operation-specific frozen value.

SQL Server's own branches: RANGE is the only strategy; add and drop are the
``SPLIT RANGE`` / ``MERGE RANGE`` chains rather than native ADD/DROP; removing
partitioning is refused in favour of a rebuild; and SPLIT/MERGE (hence add and
drop) are gated on the Enterprise feature set.
"""

import dataclasses
from datetime import date

import pytest

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.impl.sqlserver.partition.plan import SQLServerPartitionPlan
from rhosocial.activerecord.backend.suggestion import (
    CreateTableRequest,
    DropTableRequest,
    PartitionAddRequest,
    PartitionAddSuggestion,
    PartitionAnalyzeRequest,
    PartitionAnalyzeSuggestion,
    PartitionAttachRequest,
    PartitionAttachSuggestion,
    PartitionBuildRequest,
    PartitionBuildSuggestion,
    PartitionCheckRequest,
    PartitionCheckSuggestion,
    PartitionCoalesceRequest,
    PartitionCoalesceSuggestion,
    PartitionDetachRequest,
    PartitionDetachSuggestion,
    PartitionDropRequest,
    PartitionDropSuggestion,
    PartitionExchangeRequest,
    PartitionExchangeSuggestion,
    PartitionMergeRequest,
    PartitionMergeSuggestion,
    PartitionMoveRequest,
    PartitionMoveSuggestion,
    PartitionOperation,
    PartitionOptimizeRequest,
    PartitionOptimizeSuggestion,
    PartitionRebuildRequest,
    PartitionRebuildSuggestion,
    PartitionRemovePartitioningRequest,
    PartitionRemovePartitioningSuggestion,
    PartitionRepairRequest,
    PartitionRepairSuggestion,
    PartitionRetentionRequest,
    PartitionRetentionSuggestion,
    PartitionSplitRequest,
    PartitionSplitSuggestion,
    PartitionStrategy,
    PartitionSubAddRequest,
    PartitionSubAddSuggestion,
    PartitionSubCoalesceRequest,
    PartitionSubCoalesceSuggestion,
    PartitionSubDropRequest,
    PartitionSubDropSuggestion,
    PartitionSubExchangeRequest,
    PartitionSubExchangeSuggestion,
    PartitionSubMergeRequest,
    PartitionSubMergeSuggestion,
    PartitionSubMoveRequest,
    PartitionSubMoveSuggestion,
    PartitionSubSplitRequest,
    PartitionSubSplitSuggestion,
    PartitionTableDropRequest,
    PartitionTableDropSuggestion,
    PartitionTruncateRequest,
    PartitionTruncateSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.protocols import (
    PartitionAddSuggestionSupport,
    PartitionAnalyzeSuggestionSupport,
    PartitionAttachSuggestionSupport,
    PartitionBuildSuggestionSupport,
    PartitionCheckSuggestionSupport,
    PartitionCoalesceSuggestionSupport,
    PartitionDetachSuggestionSupport,
    PartitionDropSuggestionSupport,
    PartitionExchangeSuggestionSupport,
    PartitionMergeSuggestionSupport,
    PartitionMoveSuggestionSupport,
    PartitionOptimizeSuggestionSupport,
    PartitionRebuildSuggestionSupport,
    PartitionRemovePartitioningSuggestionSupport,
    PartitionRepairSuggestionSupport,
    PartitionRetentionSuggestionSupport,
    PartitionSplitSuggestionSupport,
    PartitionSubAddSuggestionSupport,
    PartitionSubCoalesceSuggestionSupport,
    PartitionSubDropSuggestionSupport,
    PartitionSubExchangeSuggestionSupport,
    PartitionSubMergeSuggestionSupport,
    PartitionSubMoveSuggestionSupport,
    PartitionSubSplitSuggestionSupport,
    PartitionTableDropSuggestionSupport,
    PartitionTruncateSuggestionSupport,
)
from rhosocial.activerecord.base.derivation import _TableDeriver

#: One row per operation: request class, protocol, value class. Spelled out
#: instead of resolved from a name so a renamed class fails at import time.
_SURFACE = {
    PartitionOperation.BUILD: (
        PartitionBuildRequest,
        PartitionBuildSuggestionSupport,
        PartitionBuildSuggestion,
    ),
    PartitionOperation.ADD: (
        PartitionAddRequest,
        PartitionAddSuggestionSupport,
        PartitionAddSuggestion,
    ),
    PartitionOperation.DROP: (
        PartitionDropRequest,
        PartitionDropSuggestionSupport,
        PartitionDropSuggestion,
    ),
    PartitionOperation.TRUNCATE: (
        PartitionTruncateRequest,
        PartitionTruncateSuggestionSupport,
        PartitionTruncateSuggestion,
    ),
    PartitionOperation.DETACH: (
        PartitionDetachRequest,
        PartitionDetachSuggestionSupport,
        PartitionDetachSuggestion,
    ),
    PartitionOperation.ATTACH: (
        PartitionAttachRequest,
        PartitionAttachSuggestionSupport,
        PartitionAttachSuggestion,
    ),
    PartitionOperation.EXCHANGE: (
        PartitionExchangeRequest,
        PartitionExchangeSuggestionSupport,
        PartitionExchangeSuggestion,
    ),
    PartitionOperation.SPLIT: (
        PartitionSplitRequest,
        PartitionSplitSuggestionSupport,
        PartitionSplitSuggestion,
    ),
    PartitionOperation.MERGE: (
        PartitionMergeRequest,
        PartitionMergeSuggestionSupport,
        PartitionMergeSuggestion,
    ),
    PartitionOperation.COALESCE: (
        PartitionCoalesceRequest,
        PartitionCoalesceSuggestionSupport,
        PartitionCoalesceSuggestion,
    ),
    PartitionOperation.REMOVE_PARTITIONING: (
        PartitionRemovePartitioningRequest,
        PartitionRemovePartitioningSuggestionSupport,
        PartitionRemovePartitioningSuggestion,
    ),
    PartitionOperation.MOVE: (
        PartitionMoveRequest,
        PartitionMoveSuggestionSupport,
        PartitionMoveSuggestion,
    ),
    PartitionOperation.ANALYZE: (
        PartitionAnalyzeRequest,
        PartitionAnalyzeSuggestionSupport,
        PartitionAnalyzeSuggestion,
    ),
    PartitionOperation.CHECK: (
        PartitionCheckRequest,
        PartitionCheckSuggestionSupport,
        PartitionCheckSuggestion,
    ),
    PartitionOperation.OPTIMIZE: (
        PartitionOptimizeRequest,
        PartitionOptimizeSuggestionSupport,
        PartitionOptimizeSuggestion,
    ),
    PartitionOperation.REBUILD: (
        PartitionRebuildRequest,
        PartitionRebuildSuggestionSupport,
        PartitionRebuildSuggestion,
    ),
    PartitionOperation.REPAIR: (
        PartitionRepairRequest,
        PartitionRepairSuggestionSupport,
        PartitionRepairSuggestion,
    ),
    PartitionOperation.RETENTION: (
        PartitionRetentionRequest,
        PartitionRetentionSuggestionSupport,
        PartitionRetentionSuggestion,
    ),
    PartitionOperation.TABLE_DROP: (
        PartitionTableDropRequest,
        PartitionTableDropSuggestionSupport,
        PartitionTableDropSuggestion,
    ),
    PartitionOperation.SUB_ADD: (
        PartitionSubAddRequest,
        PartitionSubAddSuggestionSupport,
        PartitionSubAddSuggestion,
    ),
    PartitionOperation.SUB_DROP: (
        PartitionSubDropRequest,
        PartitionSubDropSuggestionSupport,
        PartitionSubDropSuggestion,
    ),
    PartitionOperation.SUB_SPLIT: (
        PartitionSubSplitRequest,
        PartitionSubSplitSuggestionSupport,
        PartitionSubSplitSuggestion,
    ),
    PartitionOperation.SUB_MERGE: (
        PartitionSubMergeRequest,
        PartitionSubMergeSuggestionSupport,
        PartitionSubMergeSuggestion,
    ),
    PartitionOperation.SUB_MOVE: (
        PartitionSubMoveRequest,
        PartitionSubMoveSuggestionSupport,
        PartitionSubMoveSuggestion,
    ),
    PartitionOperation.SUB_EXCHANGE: (
        PartitionSubExchangeRequest,
        PartitionSubExchangeSuggestionSupport,
        PartitionSubExchangeSuggestion,
    ),
    PartitionOperation.SUB_COALESCE: (
        PartitionSubCoalesceRequest,
        PartitionSubCoalesceSuggestionSupport,
        PartitionSubCoalesceSuggestion,
    ),
}

#: The points this dialect answers at all; the rest are structural skips.
_IMPLEMENTED = frozenset(
    {
        PartitionOperation.BUILD,
        PartitionOperation.ADD,
        PartitionOperation.DROP,
        PartitionOperation.EXCHANGE,
        PartitionOperation.MERGE,
        PartitionOperation.REMOVE_PARTITIONING,
        PartitionOperation.RETENTION,
        PartitionOperation.SPLIT,
        PartitionOperation.TABLE_DROP,
    }
)

_SUBPARTITION_POINTS = (
    PartitionOperation.SUB_ADD,
    PartitionOperation.SUB_DROP,
    PartitionOperation.SUB_SPLIT,
    PartitionOperation.SUB_MERGE,
    PartitionOperation.SUB_MOVE,
    PartitionOperation.SUB_EXCHANGE,
    PartitionOperation.SUB_COALESCE,
)


@pytest.fixture
def dialect():
    return SQLServerDialect(version=(2022, 0, 0))


def _plan():
    return SQLServerPartitionPlan(
        function="pf_logs",
        data_type="DATE",
        boundaries=(date(2026, 1, 1), date(2026, 2, 1)),
        scheme="ps_logs",
        all_filegroup="PRIMARY",
    )


def _assert_invariants(answer, request):
    assert dataclasses.is_dataclass(answer)
    assert "reason" not in {field.name for field in dataclasses.fields(answer)}
    if answer.state is SuggestionValueState.VALUED:
        assert answer.operations and answer.is_actionable
    else:
        assert answer.operations == () and not answer.is_actionable
    if answer.status is SuggestionAnswerStatus.REFUSED:
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives
        assert all(isinstance(item, PartitionOperation) for item in answer.alternatives)
    assert answer.reports_cover(request.requested)


@pytest.mark.parametrize("operation", list(_SURFACE), ids=lambda item: item.value)
def test_protocol_presence_and_resolution_agree(dialect, operation):
    request_class, protocol, value_class = _SURFACE[operation]
    method_name = f"suggest_partition_{operation.value}"
    offered = isinstance(dialect, protocol)
    assert offered == (method_name in dir(dialect)), operation
    assert offered == (operation in _IMPLEMENTED), operation

    request = request_class(strategy=PartitionStrategy.RANGE)
    resolution = _TableDeriver.partition_suggestion_outcome(dialect, request)
    assert resolution.implemented is offered, operation
    if offered:
        assert type(resolution.answer) is value_class
        _assert_invariants(resolution.answer, request)
    else:
        assert resolution.answer is None, operation


def test_no_family_maintenance_method(dialect):
    """Every operation is its own protocol; no family dispatcher survives."""
    assert "suggest_partition_maintenance" not in dir(dialect)


def test_sqlserver_has_no_subpartition_maintenance_points(dialect):
    """SQL Server has no subpartitioning, so those points are structurally absent."""
    for operation in _SUBPARTITION_POINTS:
        _, protocol, _ = _SURFACE[operation]
        assert not isinstance(dialect, protocol)
        assert f"suggest_partition_{operation.value}" not in dir(dialect)


def test_create_and_drop_table_are_a_typed_pair(dialect):
    table = Table(dialect, "orders", schema_name="dbo")
    create = dialect.suggest_create_table(CreateTableRequest(table=table))
    assert create.inline is True

    drop = dialect.suggest_drop_table(DropTableRequest(table=table))
    assert drop.inline is True
    assert drop.statements[0].table is table
    assert drop.statements[0].table.schema_name == "dbo"


def test_table_drop_carries_the_table_reference(dialect):
    table = Table(dialect, "orders", schema_name="dbo")
    answer = dialect.suggest_partition_table_drop(
        PartitionTableDropRequest(strategy=PartitionStrategy.RANGE, table=table)
    )
    assert answer.state is SuggestionValueState.VALUED
    assert answer.operations[0].to_sql()[0] == "DROP TABLE [dbo].[orders]"


def test_lifecycle_requests_reject_bare_table_names():
    with pytest.raises(TypeError, match="Table reference"):
        CreateTableRequest(table="orders")
    with pytest.raises(TypeError, match="Table reference"):
        DropTableRequest(table="orders")
    with pytest.raises(TypeError, match="Table reference"):
        PartitionTableDropRequest(strategy=PartitionStrategy.RANGE, table="orders")


def test_exchange_switches_a_partition_to_a_table(dialect):
    """SWITCH PARTITION is SQL Server's exchange mechanism."""
    source = Table(dialect, "orders", schema_name="dbo")
    target = Table(dialect, "archive", schema_name="dbo")
    request = PartitionExchangeRequest(
        strategy=PartitionStrategy.RANGE, table=source, names=("2",), target=(target,)
    )
    answer = dialect.suggest_partition_exchange(request)
    assert answer.state is SuggestionValueState.VALUED
    assert answer.operations[0].to_sql()[0] == (
        "ALTER TABLE [dbo].[orders] SWITCH PARTITION 2 TO [dbo].[archive]"
    )


def test_non_range_strategies_are_refused(dialect):
    build = dialect.suggest_partition_build(PartitionBuildRequest(strategy=PartitionStrategy.HASH))
    assert build.status is SuggestionAnswerStatus.REFUSED
    assert build.state is SuggestionValueState.ABSENT

    merge = dialect.suggest_partition_merge(PartitionMergeRequest(strategy=PartitionStrategy.LIST))
    assert merge.status is SuggestionAnswerStatus.REFUSED


def test_remove_partitioning_refuses_to_rebuild(dialect):
    answer = dialect.suggest_partition_remove_partitioning(
        PartitionRemovePartitioningRequest(strategy=PartitionStrategy.RANGE)
    )
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert answer.alternatives == (PartitionOperation.REBUILD,)


def test_add_is_next_used_then_split(dialect):
    answer = dialect.suggest_partition_add(
        PartitionAddRequest(strategy=PartitionStrategy.RANGE, definitions=(_plan(),))
    )
    assert answer.state is SuggestionValueState.VALUED
    assert [node.to_sql()[0] for node in answer.operations] == [
        "ALTER PARTITION SCHEME [ps_logs] NEXT USED [PRIMARY]",
        "ALTER PARTITION FUNCTION [pf_logs] () SPLIT RANGE ('2026-02-01')",
    ]


def test_drop_is_merge_range(dialect):
    answer = dialect.suggest_partition_drop(
        PartitionDropRequest(
            strategy=PartitionStrategy.RANGE, table=_plan(), names=(date(2026, 1, 1),)
        )
    )
    assert answer.state is SuggestionValueState.VALUED
    assert [node.to_sql()[0] for node in answer.operations] == [
        "ALTER PARTITION FUNCTION [pf_logs] () MERGE RANGE ('2026-01-01')"
    ]


def test_split_marks_next_used_before_the_split(dialect):
    answer = dialect.suggest_partition_split(
        PartitionSplitRequest(
            strategy=PartitionStrategy.RANGE, table=_plan(), source=date(2026, 3, 1)
        )
    )
    assert [node.to_sql()[0] for node in answer.operations] == [
        "ALTER PARTITION SCHEME [ps_logs] NEXT USED [PRIMARY]",
        "ALTER PARTITION FUNCTION [pf_logs] () SPLIT RANGE ('2026-03-01')",
    ]


def test_retention_merges_boundaries_at_or_before_the_cutoff(dialect):
    answer = dialect.suggest_partition_retention(
        PartitionRetentionRequest(
            strategy=PartitionStrategy.RANGE, table=_plan(), cutoff=date(2026, 2, 1)
        )
    )
    assert answer.state is SuggestionValueState.VALUED
    assert [node.to_sql()[0] for node in answer.operations] == [
        "ALTER PARTITION FUNCTION [pf_logs] () MERGE RANGE ('2026-01-01')",
        "ALTER PARTITION FUNCTION [pf_logs] () MERGE RANGE ('2026-02-01')",
    ]


def test_split_and_merge_refuse_without_enterprise_features():
    standard = SQLServerDialect(version=(2022, 0, 0), edition="Standard Edition (64-bit)")
    plan = _plan()
    for request in (
        PartitionSplitRequest(strategy=PartitionStrategy.RANGE, table=plan),
        PartitionMergeRequest(strategy=PartitionStrategy.RANGE, table=plan),
    ):
        resolution = _TableDeriver.partition_suggestion_outcome(standard, request)
        assert resolution.implemented is True
        assert resolution.answer.status is SuggestionAnswerStatus.REFUSED
    # add and drop are the split/merge chains, so the edition gate reaches them too.
    for request in (
        PartitionAddRequest(strategy=PartitionStrategy.RANGE, definitions=(plan,)),
        PartitionDropRequest(
            strategy=PartitionStrategy.RANGE, table=plan, names=(date(2026, 1, 1),)
        ),
    ):
        assert (
            _TableDeriver.partition_suggestion_outcome(standard, request).answer.status
            is SuggestionAnswerStatus.REFUSED
        )
